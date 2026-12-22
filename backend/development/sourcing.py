"""Private purchasing documents. Never put supplier evidence in the shop HTML."""
import csv
import io
import re
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

from pydantic import Field
from backend.shared.contracts import StrictModel

FIELDS = {
    "최소 주문": r"최소\s*(?:구매|주문|수량|발주)|MOQ|\d+\s*(?:장|개)\s*이상",
    "도매 단가": r"단가|도매가|사입가|공급가",
    "샘플": r"샘플|견본",
    "배송·납기": r"배송|출고|납기|배송비",
    "교환·반품": r"반품|교환|불량",
}
STEPS = [
    "판매할 품목과 목표 판매가를 정하고 색상·사이즈별로 초도 수량을 나눕니다.",
    "입점 조건과 사업자 인증 방법을 확인한 뒤 같은 제품 사양으로 공급처 두 곳 이상에 견적을 요청합니다.",
    "샘플을 주문해 실측, 원단, 봉제와 세탁 후 변형을 기록합니다. 사진 사용 허락도 받아 두세요.",
    "단가 × 수량에 배송·검수·포장비를 더해 초도 비용을 비교하고, 불량 교환 조건과 재입고 일정을 문서로 받습니다.",
    "소량 사입 후 실제 입고분만 재고에 반영하고 색상·사이즈별 판매 속도로 추가 발주량을 정합니다.",
]


class Product(StrictModel):
    name: str = Field(min_length=1, max_length=40, pattern=r"^[^\x00-\x1f<>]+$")
    price: int = Field(ge=0, le=10**9, strict=True)
    color: str = Field(min_length=1, max_length=15, pattern=r"^[^\x00-\x1f<>]+$")
    stock: list[int] = Field(min_length=3, max_length=3)


class Catalog(StrictModel):
    version: int = Field(ge=1)
    brand: str = Field(min_length=1, max_length=24, pattern=r"^[^\x00-\x1f<>]+$")
    products: list[Product] = Field(min_length=1, max_length=18)


def collection(topic, price):
    styles = [("티셔츠", "릴랙스 티셔츠"), ("후드", "코튼 후디"), ("맨투맨", "크루 맨투맨"),
              ("원피스", "플레어 원피스"), ("니트", "라운드 니트"), ("셔츠", "오버 셔츠"),
              ("데님|청바지", "스트레이트 데님"), ("바지|팬츠", "와이드 팬츠")]
    first = next((name for key, name in styles if re.search(key,topic)), "릴랙스 티셔츠")
    names = list(dict.fromkeys([first, "오버 셔츠", "와이드 팬츠", "코튼 후디"]))[:3]
    return [dict(name=name, price=price if price is not None else 29000, color=color, stock=stock)
            for name,color,stock in zip(names, ["오트", "네이비", "세이지"], [[3,5,0],[2,4,4],[0,2,2]])]


def comparison(sources):
    rows = []
    seen = set()
    for src in sources:
        try:
            url = urlsplit(src["url"])
            if url.scheme not in ("http", "https") or not url.hostname or url.username or url.hostname in seen:
                continue
        except (KeyError,ValueError):
            continue
        evidence = " ".join(src["evidence"].split())
        if not re.search("도매|사입|공급가|도매가|최소주문", src["title"]+evidence):
            continue
        excerpts = {}
        for label,pattern in FIELDS.items():
            match = re.search(pattern, evidence, re.I)
            excerpts[label] = evidence[max(0,match.start()-23):match.end()+44] if match else "미확인"
        if all(value=="미확인" for value in excerpts.values()):
            continue
        seen.add(url.hostname)
        rows.append(dict(id=src["source_id"], title=src["title"][:90], url=src["url"], excerpts=excerpts))
        if len(rows) == 6:
            break
    return rows


def dossier(raw, model):
    name = model["products"][0]["name"]
    rows = comparison(raw.get("sources", [])) if raw["mode"] == "LIVE" else []
    return dict(steps=STEPS, rows=rows, fields=list(FIELDS), inquiry=(
        f"안녕하세요. {model['brand']}에서 {name} 초도 사입을 검토하고 있습니다.\n"
        "① 사업자 등록 및 거래 절차 ② 색상·사이즈 혼합 최소 수량과 수량별 단가(부가세 포함 여부) "
        "③ 샘플 비용과 본 발주 시 차감 여부 ④ 출고일·배송비·재입고 주기 "
        "⑤ 불량 교환과 반품 기준 ⑥ 상세 사진 사용 범위를 알려주실 수 있을까요?\n"
        "원단 혼용률, 실측표와 견적 유효기간도 부탁드립니다. 감사합니다."))


def export(path, doc):
    def cell(text):
        return "'"+text if text.lstrip().startswith(("=", "+", "-", "@")) else text
    buf = io.StringIO(newline="")
    out = csv.writer(buf)
    out.writerow(["검색 자료 · 계약 전 확인", "원문", *FIELDS, "확인 단가(원)", "수량", "부대비용", "합계"])
    for row in doc["rows"]:
        out.writerow([cell(x) for x in [row["title"],row["url"], *row["excerpts"].values()]])
    for i in range(2):
        out.writerow([f"견적 후보 {i+1}", "", *(["미확인"]*len(FIELDS))])
    with ZipFile(path/"sourcing.zip","w",compression=ZIP_DEFLATED) as z:
        z.writestr("sourcing.csv",buf.getvalue().encode("utf-8-sig"))
        z.writestr("inquiry.txt",doc["inquiry"].encode("utf-8-sig"))
        z.writestr("guide.txt",("검색 발췌는 거래 확정 조건이 아닙니다. 원문과 거래처 회신을 확인하세요.\n\n" +
                               "\n".join(f"{i}. {s}" for i,s in enumerate(STEPS,1))+
                               "\n\napM https://www.apmstyle.com/ko/\n신상마켓 https://play.google.com/store/apps/details?hl=ko&id=net.deali.ssmarket").encode("utf-8-sig"))
