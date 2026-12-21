import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen
import feedback as app
from backend.strategy.feedback import examples, start
from backend.strategy.business import Strategy
from backend.finance.loop import Alternatives, Review, Revision, score, recalibrate
from backend.finance.validation import verify


class LoopTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(app,"DB",Path(tmp.name)/"db.sqlite")
        db.start()
        self.addCleanup(db.stop)
        self.s=app.run({"op":"demo"})
        self.actual=dict(month="2026-10",customers=40,sales=400000,fixed=400000,variable=200000)

    def send(self,op,**kw):
        self.s=app.run(dict(op=op,id=self.s["id"],version=self.s["version"],**kw))

    def test_simulation(self):
        self.assertEqual(len(self.s["options"]),3)
        for o in self.s["options"]:
            self.assertEqual([x["rate"] for x in o["rows"]],[30,60,100,150])
            for x in o["rows"]: verify(x)
        r=self.s["review"]
        self.assertEqual([r[k]["rows"][0]["profit_krw"] for k in ("before","final")],[-60000,16000])
        self.assertNotIn("export",self.s)

    def test_approval_and_loss(self):
        with self.assertRaises(ValueError): self.send("actual",actual=self.actual)
        self.send("approve",choice="final")
        Strategy.model_validate(self.s["export"]["strategy"]["data"])
        verify(self.s["export"]["finance"]["data"])
        self.send("actual",actual=self.actual)
        r=self.s["review"]
        self.assertEqual(r["actual"]["delta"]["profit"],-720000)
        self.assertEqual(r["final"]["rows"][2]["profit_krw"],-86666)
        self.assertFalse(r["final"]["eligible"])
        self.send("approve",choice="keep")
        self.send("get")
        self.assertEqual(self.s["approved"]["rows"][2]["profit_krw"],520000)
        self.assertEqual(len(self.s["history"]),4)
        with self.assertRaises(ValueError): self.send("actual",actual=self.actual)
        with self.assertRaises(ValueError): app.run(dict(op="approve",id=self.s["id"],version=1,choice="final"))

    def test_zero_and_budget(self):
        for b in (None,0):
            s=app.run(dict(op="demo",budget=b))
            self.assertFalse(s["selected"]["eligible"])
        with self.assertRaises(ValueError): app.run(dict(op="demo",budget=-1))
        self.send("approve",choice="before")
        self.send("actual",actual={**self.actual,"customers":0,"sales":0})
        self.assertEqual(self.s["review"]["before"]["rows"][2]["profit_krw"],-600000)

    def test_recent_only(self):
        h=[dict(actual={**self.actual,"customers":n}) for n in (999,2,7,9)]
        self.assertEqual(recalibrate(examples()[0],h).customers,7)

    def test_model_path(self):
        ctx=json.loads((app.ROOT/"feedback_input.json").read_text(encoding="utf8"))
        calls=[]
        def fake(role,prompt,schema,payload):
            calls.append(role)
            if schema is Alternatives: return Alternatives(options=examples())
            if schema is Review: return Review(concern="loss",request="check",decision="hold")
            o=examples()[1]
            o.price+=10000
            return Revision(proposal=o,reason="inflate")
        with patch.object(app.strategy,"run",return_value=self.s["base"]),patch.object(app.finance,"run",return_value={}),patch.object(app,"caller",return_value=fake):
            s=app.run(dict(op="live",context=ctx))
        self.assertEqual(calls,["strategy","finance","strategy"])
        self.assertEqual(s["review"]["before"],s["review"]["final"])

    def test_limit(self):
        ctx=json.loads((app.ROOT/"feedback_input.json").read_text(encoding="utf8"))
        def fake(role,prompt,schema,payload):
            if schema is Alternatives: return Alternatives(options=examples())
            if schema is Review: return Review(concern="loss",request="check",decision="revise")
            o=type(examples()[0]).model_validate(payload["current"]["option"])
            o.fixed[0].amount_krw-=10000
            return Revision(proposal=o,reason="save")
        r=start(ctx,self.s["base"],{},False,fake)["review"]
        self.assertEqual(len(r["rounds"]),3)
        self.assertTrue(all(i["accepted"] for i in r["rounds"]))

    def test_http(self):
        with app.ThreadingHTTPServer(("127.0.0.1",0),app.Page) as srv:
            t=Thread(target=srv.serve_forever,daemon=True)
            t.start()
            try:
                u=f"http://127.0.0.1:{srv.server_port}/"
                with urlopen(u,timeout=4) as res: self.assertIn(app.TOKEN,res.read().decode())
                req=Request(u+"api",data=b'{"op":"list"}',headers={"X-Session":app.TOKEN})
                with urlopen(req,timeout=4) as res: self.assertEqual(json.load(res)[0]["id"],self.s["id"])
            finally:
                srv.shutdown()
                t.join()
