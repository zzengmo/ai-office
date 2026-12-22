"""Read Figma frames and prepare bounded visual references for development."""
from base64 import b64encode
from dataclasses import dataclass, field
import io
import os
import re
import struct
from urllib.parse import parse_qs, urlsplit

import httpx

API = "https://api.figma.com/v1"
MAX_PNG = 2_000_000
MAX_DIMENSION = 4096


def frame_id(link):
    url = urlsplit(link)
    match = re.fullmatch(r"/(?:design|file)/([A-Za-z0-9]{2,100})(?:/[^/]*)?/?", url.path)
    ids = parse_qs(url.query).get("node-id", [])
    if (url.scheme != "https" or url.netloc.lower() not in {"www.figma.com", "figma.com"}
            or not match or len(ids) != 1 or not re.fullmatch(r"\d{1,12}[-:]\d{1,12}", ids[0])):
        raise ValueError("Figma에서 화면 프레임의 선택 항목 링크를 복사하세요.")
    return match[1], ids[0].replace("-", ":")


@dataclass(frozen=True)
class Frame:
    name: str
    width: int
    height: int
    layers: list[dict]
    png: bytes
    photos: dict[str, str] = field(default_factory=dict)

    def describe(self):
        return dict(name=self.name, width=self.width, height=self.height, layers=self.layers)


def assert_ok(response):
    if response.status_code in (401, 403):
        raise ValueError("Figma 읽기 권한을 확인하세요. 토큰에 file_content:read와 파일 접근 권한이 필요합니다.")
    if response.status_code == 404:
        raise ValueError("현재 토큰으로 Figma 파일을 찾을 수 없습니다.")
    if response.status_code == 429:
        raise ValueError("Figma 읽기 한도에 도달했습니다. 잠시 뒤 다시 시도하세요.")
    if not response.is_success:
        raise ValueError(f"Figma에서 디자인을 불러오지 못했습니다. HTTP {response.status_code}")


def image_bytes(client, link, allowed_types):
    if not isinstance(link, str):
        raise ValueError("Figma에서 해당 시안을 이미지로 렌더링하지 못했습니다.")
    url = urlsplit(link)
    host = url.hostname or ""
    if (url.scheme != "https" or url.username or url.password or url.port not in (None, 443)
            or not (host.endswith(".figma.com") or
                    re.fullmatch(r"figma-(?:alpha-api|user-uploaded-images)\.s3(?:[.-][a-z0-9-]+)?\.amazonaws\.com", host))):
        raise ValueError("Figma 이미지의 저장 주소를 확인할 수 없습니다.")
    # A signed render URL does not need the Figma API token.
    data = bytearray()
    with client.stream("GET", link) as response:
        assert_ok(response)
        if response.headers.get("content-type", "").split(";")[0] not in allowed_types:
            raise ValueError("Figma에서 반환한 이미지 형식을 지원하지 않습니다.")
        for block in response.iter_bytes():
            data.extend(block)
            if len(data) > MAX_PNG:
                raise ValueError("Figma 렌더가 2MB를 넘습니다. 화면을 여러 프레임으로 나눠 주세요.")
    return bytes(data)


def rendered_png(client, link):
    data = image_bytes(client, link, {"image/png"})
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("Figma 렌더의 PNG 데이터를 읽을 수 없습니다.")
    width, height = struct.unpack(">II", data[16:24])
    if not (1 <= width <= MAX_DIMENSION and 1 <= height <= MAX_DIMENSION):
        raise ValueError("Figma 렌더 크기가 올바르지 않습니다.")
    return data


def summarize(root):
    result = []
    todo = [(root, 0)]
    while todo and len(result) < 70:
        node, depth = todo.pop()
        if not node.get("visible", True):
            continue
        layer = dict(type=node.get("type"), name=str(node.get("name", ""))[:75], depth=depth)
        bounds = node.get("absoluteBoundingBox")
        if bounds:
            layer["bounds"] = [round(bounds[key]) for key in ("x", "y", "width", "height")]
        if node.get("characters"):
            layer["text"] = node["characters"][:140]
        if node.get("style"):
            style = node["style"]
            layer["font"] = {key: style[key] for key in ("fontFamily", "fontSize", "fontWeight", "lineHeightPx")
                             if key in style}
        for fill in (node.get("fills") or [])[:3]:
            if fill.get("type") == "IMAGE" and fill.get("visible", True):
                ref = fill.get("imageRef")
                if isinstance(ref, str) and re.fullmatch(r"[A-Za-z0-9_-]{8,90}", ref):
                    layer["photo"] = ref
            if fill.get("type") == "SOLID" and fill.get("visible", True):
                layer["color"] = "#" + "".join(f"{round(fill['color'][key] * 255):02x}" for key in "rgb")
        for key in ("layoutMode", "itemSpacing", "paddingLeft", "paddingRight", "cornerRadius"):
            if key in node:
                layer[key] = node[key]
        result.append(layer)
        if depth < 5:
            todo.extend((child, depth + 1) for child in reversed(node.get("children", [])[:40]))
    return result


def photos_for(client, file_key, headers, layers):
    from PIL import Image

    refs = list(dict.fromkeys(layer["photo"] for layer in layers if "photo" in layer))[:6]
    if not refs:
        return {}
    response = client.get(f"{API}/files/{file_key}/images", headers=headers)
    if not response.is_success:
        return {}
    urls = response.json().get("meta", {}).get("images", {})
    photos = {}
    for ref in refs:
        try:
            source = image_bytes(client, urls.get(ref), {"image/png", "image/jpeg", "image/webp"})
            with Image.open(io.BytesIO(source), formats=("PNG", "JPEG", "WEBP")) as image:
                if image.width * image.height > 12_000_000:
                    continue
                image.thumbnail((960, 960))
                buffer = io.BytesIO()
                image.convert("RGB").save(buffer, format="WEBP", quality=84)
                if buffer.tell() <= 375_000:
                    photos[ref] = "data:image/webp;base64," + b64encode(buffer.getvalue()).decode("ascii")
        except (ValueError, OSError, Image.DecompressionBombError, httpx.HTTPError):
            continue
    return photos


def read(link):
    file_key, node_id = frame_id(link)
    token = os.getenv("FIGMA_ACCESS_TOKEN", "").strip()
    if not token:
        raise ValueError("AI OFFICE 서버에 FIGMA_ACCESS_TOKEN을 설정한 뒤 다시 시작하세요.")
    headers = {"X-Figma-Token": token}
    try:
        with httpx.Client(timeout=12, follow_redirects=False) as client:
            nodes = client.get(f"{API}/files/{file_key}/nodes", headers=headers,
                               params={"ids": node_id, "depth": 5})
            assert_ok(nodes)
            node = (nodes.json()["nodes"].get(node_id) or {}).get("document")
            bounds = (node or {}).get("absoluteBoundingBox")
            if not bounds or not node.get("children"):
                raise ValueError("요소가 들어 있는 화면 프레임을 선택하세요.")
            width, height = round(bounds["width"]), round(bounds["height"])
            if width < 180 or height < 180:
                raise ValueError("아이콘이나 버튼 단위가 아닌 전체 화면 프레임을 선택하세요.")
            image = client.get(f"{API}/images/{file_key}", headers=headers,
                               params={"ids": node_id, "format": "png", "scale": min(1, 1280 / max(width, height))})
            assert_ok(image)
            png = rendered_png(client, image.json()["images"].get(node_id))
            layers = summarize(node)
            photos = photos_for(client, file_key, headers, layers)
    except httpx.HTTPError as error:
        raise ValueError("Figma 서버에 연결하지 못했습니다. 연결을 확인하고 다시 시도하세요.") from error
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError("Figma 프레임의 디자인 데이터를 읽을 수 없습니다.") from error
    return Frame(str(node.get("name", ""))[:100], width, height, layers, png, photos)
