from backend.tests import test_integration
from backend.app import create_app
from backend.shared.demo import build_demo_handlers
from fastapi.testclient import TestClient
import unittest


class DeskTests(unittest.TestCase):
    setUp = test_integration.IntegrationTests.setUp
    post = test_integration.IntegrationTests.post
    get = test_integration.IntegrationTests.get
    confirm = test_integration.IntegrationTests.confirm

    def test_revision(self):
        app = create_app(db_path=self.path)
        with TestClient(app) as c:
            p = self.confirm(c)
            self.assertEqual(c.get(p+'/desk').status_code,200)
            args = dict(choice="final", approval_version=1, terms=dict(
                budget=800000, startup=850000, price=2000, customers=50, unit=2000, fixed=150000, marketing=35000))
            preview = self.post(c,p+'/finance/preview',args)
            self.assertEqual(preview["gap"],50000)
            self.assertIsNone(preview["rows"][2]["break_even_customers"])
            self.assertEqual(preview["rows"][2]["profit_krw"],-185000)
            self.assertEqual(self.get(c,p+'/evidence')["project"]["budget_krw"],1000000)
            args["terms"]["price"]=12000
            self.post(c,p+'/finance/approve',args)
            self.post(c,p+'/finance/approve',args,409)
            d=self.get(c,p+'/evidence')
            self.assertEqual(d["notes"]["mode"],"DEMO")
            self.assertFalse(d["notes"]["research"]["queries"])
            self.assertEqual(d["project"]["budget_krw"],800000)
            f=d["results"]["finance"]["data"]
            self.assertEqual(f["profit_krw"],315000)
            self.assertEqual(f["break_even_customers"],19)
            for k in ("marketing","report"):
                self.assertEqual(d["notes"][k]["inputs"]["finance"]["data"],f)
                self.assertEqual(d["notes"][k]["inputs"]["strategy"]["data"]["pricing_assumptions"]["price_krw"],12000)
            self.assertLessEqual(d["results"]["marketing"]["data"]["monthly_budget_krw"],35000)
            self.post(c,p+'/checklist',{"index":1,"done":True})
            self.post(c,p+'/classification',dict(source_id="S999",category="공식 통계",reason="test"),422)
        with TestClient(create_app(db_path=self.path)) as c:
            self.assertTrue(self.get(c,p+'/evidence')["notes"]["done1"])

    def test_revised_actuals_refresh(self):
        with TestClient(create_app(db_path=self.path)) as c:
            p=self.confirm(c)
            self.post(c,p+'/finance/approve',dict(choice='final',approval_version=1))
            self.post(c,p+'/finance/actuals',dict(month='2026-12',customers=40,sales=400000,fixed=400000,variable=200000))
            flow=self.get(c,p+'/finance/review')['flow']
            self.post(c,p+'/finance/approve',dict(choice='final',approval_version=flow['approval_version'],
                terms=dict(budget=1000000,startup=700000,price=13700,customers=52,unit=3100,fixed=200000,marketing=40000)))
            d=self.get(c,p+'/evidence')
            self.assertEqual(d['state']['status'],'completed')
            for k in ('marketing','report'):
                self.assertEqual(d['notes'][k]['inputs']['finance']['data']['price_krw'],13700)
            self.assertNotIn('report',d['notes']['marketing']['inputs'])

    def test_retry(self):
        handlers=build_demo_handlers()
        original=handlers["research"]
        n=[]
        def unstable(ctx):
            if not n:
                n.append(1)
                raise RuntimeError("offline")
            return original(ctx)
        handlers["research"]=unstable
        with TestClient(create_app(handlers=handlers,db_path=self.path)) as c:
            p=self.confirm(c)
            self.assertEqual(self.get(c,p+'/status')["status"],"failed")
            self.post(c,p+'/retry',{})
            self.assertEqual(self.get(c,p+'/status')["status"],"awaiting_finance_approval")
            self.post(c,p+'/retry',{},409)

    def test_unknown_inline_id(self):
        handlers=build_demo_handlers()
        strategy=handlers["strategy"]
        def invalid(ctx):
            execution=strategy(ctx)
            execution.output.data["value_proposition"]="근거 [S999]"
            return execution
        handlers["strategy"]=invalid
        with TestClient(create_app(handlers=handlers,db_path=self.path)) as c:
            p=self.confirm(c)
            task=next(t for t in self.get(c,p+'/status')["tasks"] if t["task_key"]=="strategy")
            self.assertIn("S999",task["error"])
