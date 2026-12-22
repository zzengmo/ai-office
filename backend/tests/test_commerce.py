"""Operating storefront behavior, inventory and access regression tests."""

from contextlib import ExitStack
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from backend.app import create_app


HEADERS = {"X-Office-Shop":"store"}


class CommerceTests(unittest.TestCase):
    def setUp(self):
        storage=TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.app=create_app(db_path=Path(storage.name)/"store.db",live_mode=False)
        self.client_stack=self.enterContext(ExitStack())
        self.client=self.client_stack.enter_context(TestClient(self.app))
        self.shop=self.start("의류 쇼핑몰 창업할게")
        self.api=self.shop+"/api"

    def start(self,prompt):
        started=self.client.post("/projects",json={"prompt":prompt}).raise_for_status().json()
        return "/projects/"+started["project_id"]+"/shop"

    def sign_up(self,email="buyer@example.test",client=None):
        return (client or self.client).post(self.api+"/signup",headers=HEADERS,
            json={"email":email,"name":"테스트 고객","password":"test-customer-517!"}).raise_for_status().json()

    def add(self,name="테스트 셔츠",stock=2):
        body=dict(name=name,category="상의",price=45900,description="면 100%, 오버핏",state="active",
                  variants=[dict(color="화이트",size="M",stock=stock)])
        pid=self.client.post(self.api+"/admin/products",headers=HEADERS,json=body).raise_for_status().json()["id"]
        return next(x for x in self.client.get(self.api+"/catalog").json()["products"] if x["id"]==pid)

    def order_body(self,product,qty=1):
        return dict(request_id=uuid4().hex,recipient="테스트 고객",phone="010-0000-0000",address="테스트시 샘플로 10",
                    items=[dict(variant_id=product["variants"][0]["id"],quantity=qty,unit_price=product["price"])])

    def test_shop_opens_before_finance_and_catalog_mutations_persist(self):
        project=self.shop.removesuffix("/shop")
        self.assertEqual(self.client.get(project+"/status").json()["status"],"awaiting_confirmation")
        self.assertTrue(self.client.get(project+"/status").json()["development"]["commerce"])
        self.client.get(self.shop).raise_for_status()
        self.client.get(self.shop+"/manage").raise_for_status()
        p=self.add()
        image=io.BytesIO()
        Image.new("RGB",(80,100),"white").save(image,"PNG")
        photo=self.client.post(self.api+"/admin/products/"+p["id"]+"/photos",content=image.getvalue(),
                               headers=HEADERS).raise_for_status().json()["id"]
        self.assertEqual(self.client.get(self.api+"/photo/"+photo).headers["content-type"],"image/webp")
        editor=dict(name=p["name"],category=p["category"],price=49900,description=p["description"],state="hidden",
                    revision=p["revision"],variants=[dict(color="화이트",size="M",stock=3)])
        self.client.put(self.api+"/admin/products/"+p["id"],headers=HEADERS,json=editor).raise_for_status()
        self.assertNotIn(p["id"],[x["id"] for x in self.client.get(self.api+"/catalog").json()["products"]])
        self.assertEqual(self.client.put(self.api+"/admin/products/"+p["id"],headers=HEADERS,json=editor).status_code,409)
        self.client.delete(self.api+"/admin/products/"+p["id"],headers=HEADERS).raise_for_status()
        db=self.app.state.runner.database
        self.client_stack.close()
        restarted=create_app(db_path=db.path,live_mode=False)
        with TestClient(restarted) as other:
            saved=next(x for x in other.get(self.api+"/admin").json()["products"] if x["id"]==p["id"])
        self.assertEqual((saved["state"],saved["price"],saved["images"]),("archived",49900,[photo]))

    def test_bulk_registration_groups_variants_and_preserves_existing_stock(self):
        template=self.client.get(self.api+"/admin/product-template").raise_for_status().content
        bulk=self.client.post(self.api+"/admin/product-import",headers=HEADERS,content=template).raise_for_status().json()
        self.assertEqual(bulk,dict(products=1,variants=2,state="hidden"))
        self.assertEqual(self.client.post(self.api+"/admin/product-import",headers=HEADERS,content=template).status_code,409)
        sample=next(p for p in self.client.get(self.api+"/admin").json()["products"] if p["name"]=="스탠다드 셔츠")
        self.assertEqual([v["stock"] for v in sample["variants"]],[6,8])
        self.assertNotIn(sample["id"],[p["id"] for p in self.client.get(self.api+"/catalog").json()["products"]])

    def test_order_is_idempotent_scoped_and_cancellation_restores_stock(self):
        p=self.add(stock=2)
        data=self.order_body(p,2)
        self.assertEqual(self.client.post(self.api+"/orders",headers=HEADERS,json=data).status_code,401)
        person=self.sign_up()
        self.assertNotIn("password",person)
        oid=self.client.post(self.api+"/orders",headers=HEADERS,json=data).raise_for_status().json()["id"]
        self.assertEqual(self.client.post(self.api+"/orders",headers=HEADERS,json=data).json()["id"],oid)
        self.assertEqual(self.client.post(self.api+"/orders",headers=HEADERS,json=self.order_body(p)).status_code,409)
        self.assertEqual(self.client.get(self.api+"/orders").json()[0]["total"],91800)
        outsider=TestClient(self.app)
        self.sign_up("outside@example.test",outsider)
        self.assertEqual(outsider.get(self.api+"/orders").json(),[])
        self.assertEqual(outsider.post(self.api+f"/orders/{oid}/cancel",headers=HEADERS).status_code,404)
        self.client.post(self.api+f"/orders/{oid}/cancel",headers=HEADERS).raise_for_status()
        self.client.post(self.api+f"/orders/{oid}/cancel",headers=HEADERS).raise_for_status()
        saved=next(x for x in self.client.get(self.api+"/catalog").json()["products"] if x["id"]==p["id"])
        self.assertEqual(saved["variants"][0]["stock"],2)
        new=self.client.post(self.api+"/orders",headers=HEADERS,json=self.order_body(p)).raise_for_status().json()
        self.assertEqual(self.client.put(self.api+"/admin/members/"+person["id"],headers=HEADERS,
                                      json={"state":"deleted"}).status_code,409)
        endpoint=self.api+"/admin/orders/"+new["id"]
        self.assertEqual(self.client.put(endpoint,headers=HEADERS,json={"state":"shipped","tracking":"DEMO-01"}).status_code,409)
        for state,track in (("confirmed",""),("shipped","DEMO-01"),("delivered","")):
            self.client.put(endpoint,headers=HEADERS,json={"state":state,"tracking":track}).raise_for_status()
        self.client.put(self.api+"/admin/members/"+person["id"],headers=HEADERS,json={"state":"deleted"}).raise_for_status()
        self.assertEqual(self.client.get(self.api+"/orders").status_code,401)
        self.assertEqual(self.client.get(self.api+"/admin").json()["orders"][0]["phone"],"")

    def test_operator_rejects_foreign_origin_and_shop_scope(self):
        p=self.add()
        self.assertEqual(self.client.delete(self.api+"/admin/products/"+p["id"]).status_code,403)
        self.assertEqual(self.client.delete(self.api+"/admin/products/"+p["id"],headers={
            **HEADERS,"Origin":"https://example.test"}).status_code,403)
        other=self.start("아동복 창업")
        self.assertEqual(self.client.delete(other+"/api/admin/products/"+p["id"],headers=HEADERS).status_code,404)
        remote=TestClient(self.app,base_url="https://store.example.test",client=("198.51.100.10",443))
        remote.get(self.api+"/catalog").raise_for_status()
        self.assertEqual(remote.get(self.api+"/admin").status_code,403)
