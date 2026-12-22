import io
import os
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from backend.development import agent, figma


def png(width=32, height=24):
    data = io.BytesIO()
    Image.new("RGB", (width, height), "#282e26").save(data, "PNG")
    return data.getvalue()


class FigmaTests(unittest.TestCase):
    def test_frame_link_requires_figma_and_selection(self):
        self.assertEqual(figma.frame_id("https://www.figma.com/design/Shop123/Collection?node-id=1-2"),
                         ("Shop123", "1:2"))
        for invalid in (
            "https://www.figma.com.example.com/design/Shop123?node-id=1-2",
            "https://www.figma.com/design/Shop123",
            "http://www.figma.com/design/Shop123?node-id=1-2",
            "https://www.figma.com/design/Shop123?node-id=1-2&node-id=3-4",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                figma.frame_id(invalid)

    def test_design_import_keeps_token_off_image_origin(self):
        asset = "photoshirt123"
        root = {"name": "Collection", "type": "FRAME",
                "absoluteBoundingBox": {"x": 0, "y": 0, "width": 1200, "height": 840},
                "children": [{"name": "Headline", "type": "TEXT", "characters": "Linen collection"},
                             {"name": "Shirt", "type": "RECTANGLE",
                              "fills": [{"type": "IMAGE", "imageRef": asset}]}]}

        def request(req):
            if req.url.host == "api.figma.com":
                self.assertEqual(req.headers["X-Figma-Token"], "test")
                if req.url.path.endswith("/nodes"):
                    self.assertEqual(req.url.params["ids"], "1:2")
                    return httpx.Response(200, json={"nodes": {"1:2": {"document": root}}})
                if "/files/" in req.url.path:
                    return httpx.Response(200, json={"meta": {"images": {asset: "https://images.figma.com/shirt"}}})
                return httpx.Response(200, json={"images": {"1:2": "https://images.figma.com/preview"}})
            self.assertEqual(req.url.host, "images.figma.com")
            self.assertNotIn("X-Figma-Token", req.headers)
            return httpx.Response(200, headers={"Content-Type": "image/png"}, content=png())

        client = httpx.Client(transport=httpx.MockTransport(request))
        with patch.dict(os.environ, FIGMA_ACCESS_TOKEN="test"), patch.object(figma.httpx, "Client", return_value=client):
            frame = figma.read("https://www.figma.com/design/Shop123?node-id=1-2")
        self.assertEqual(frame.width, 1200)
        self.assertEqual(frame.layers[1]["text"], "Linen collection")
        self.assertEqual(frame.png, png())
        self.assertTrue(frame.photos[asset].startswith("data:image/webp;base64,"))

    def test_only_supplied_photo_ids_can_be_embedded(self):
        content = dict(css="body{color:#222;background:#eee}", javascript="window.officeStore.write({view:'catalog'});",
                       changes="Render product photo")
        html = '<main>Catalog\n<img data-asset="photoshirt123" alt="린넨 셔츠"></main>'
        code = agent.Code(html=html, **content)
        spec = type("Spec", (), {"title": "Catalog"})()
        photo = "data:image/webp;base64,AAAAAAAABBBB"
        with self.assertRaises(ValueError):
            agent.wrap(code, spec, "sample")
        rendered = agent.wrap(code, spec, "sample", {"photoshirt123": photo})
        self.assertIn(photo, rendered)
        with self.assertRaises(ValueError):
            agent.wrap(agent.Code(html=html.replace("data-asset", "src"), **content), spec, "sample")
