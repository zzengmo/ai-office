from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.agenda import check_day
from backend.app import create_app
from backend.development import agent, runtime
from backend.shared.demo import build_demo_handlers


class AgendaTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"projects.sqlite"

    def make(self, live=False):
        path=self.path.with_name("live.sqlite") if live else self.path
        return create_app(db_path=path,handlers=build_demo_handlers(),live_mode=live)

    def wait_until(self,client,url,key,value):
        deadline=monotonic()+20
        while monotonic()<deadline:
            if client.get(url).raise_for_status().json().get(key)==value:
                return
            sleep(.035)
        self.fail(f"{key} did not reach {value}: {client.get(url).json()}")

    def test_today_uses_current_orders_and_one_persisted_check_per_day(self):
        app=self.make()
        with TestClient(app) as client:
            pid=client.post("/projects",json={"prompt":"의류 쇼핑몰 창업할게"}).raise_for_status().json()["project_id"]
            base="/projects/"+pid
            db=app.state.database
            day=datetime(2026,2,3,15,5,tzinfo=timezone.utc)
            self.assertTrue(check_day(db,pid,day))
            self.assertFalse(check_day(db,pid,day))
            with db.connection() as conn:
                entry=conn.execute("SELECT day,checked_at FROM office_daily_checks WHERE project_id=? AND day='2026-02-04'",(pid,)).fetchone()
                self.assertIn("+09:00",entry["checked_at"])
            self.assertTrue(check_day(db,pid,day+timedelta(days=1)))
            endpoint=base+"/agenda"
            self.assertEqual(client.post(endpoint).status_code,403)
            latest=client.post(endpoint,headers={"X-Office-Action":"agenda"}).raise_for_status().json()
            stamp=latest["checked_at"]
            self.assertTrue(latest["storefront"])
            self.assertEqual(latest["counts"]["awaiting_confirmation"],0)
            self.assertGreater(latest["counts"]["sold_out"],0)
            shop=base+"/shop/api"
            headers={"X-Office-Shop":"store"}
            client.post(shop+"/signup",json={"email":"trial@example.test","name":"시연 고객",
                        "password":"regression-381!"},headers=headers).raise_for_status()
            item=client.get(shop+"/catalog").json()["products"][0]
            variant=next(v for v in item["variants"] if v["stock"]>0)
            client.post(shop+"/orders",json={"request_id":"a"*32,"recipient":"시연 고객","phone":"010-0000-0000",
                        "address":"테스트 주소 300", "items":[{"variant_id":variant["id"],"quantity":1,"unit_price":item["price"]}]},
                        headers=headers).raise_for_status()
            refreshed=client.get(endpoint).json()
            self.assertEqual(refreshed["checked_at"],stamp)
            self.assertEqual(refreshed["checked_counts"]["awaiting_confirmation"],0)
            self.assertEqual(refreshed["counts"]["awaiting_confirmation"],1)
            self.assertTrue(any(t["kind"]=="orders" for t in refreshed["tasks"]))

    def test_boot_resumes_demo_and_queued_live_but_does_not_replay_in_flight_live(self):
        pending={}
        for name,mode,running in (
            ("demo_interrupted","DEMO",True),("live_queued","LIVE",False),("live_interrupted","LIVE",True)
        ):
            runner=self.make(live=mode=="LIVE").state.runner
            pid=runner.create_project(name)["project_id"]
            pending[name]=pid
            with runner.database.transaction() as conn:
                runtime.note(conn,pid,"mode",mode)
            if running:
                self.assertEqual(runner._claim_next_task(pid)[1],"discover")
        with TestClient(self.make()) as client:
            self.wait_until(client,f"/projects/{pending['demo_interrupted']}/status","status","awaiting_confirmation")
        with TestClient(self.make(live=True)) as client:
            self.wait_until(client,f"/projects/{pending['live_queued']}/status","status","awaiting_confirmation")
            prefix=f"/projects/{pending['live_interrupted']}"
            self.assertEqual(client.get(prefix+"/status").json()["status"],"failed")
            self.assertEqual(client.get(prefix+"/agenda").json()["tasks"][0]["target"],"retry_workflow")
            client.post(prefix+"/retry").raise_for_status()
            self.assertEqual(client.get(prefix+"/status").json()["status"],"awaiting_confirmation")

    def test_finished_report_and_saved_request_survive_restart(self):
        app=self.make()
        with TestClient(app) as c:
            pid=c.post("/projects",json={"prompt":"의류 쇼핑몰 창업"}).raise_for_status().json()["project_id"]
            base="/projects/"+pid
            c.post(base+"/confirm",json={"candidate_id":"candidate-01"}).raise_for_status()
            with patch("backend.development.runtime.check"):
                c.post(base+"/finance/approve",json={"choice":"final"}).raise_for_status()
            c.get(base+"/results/report").raise_for_status()
            db=app.state.database
            with db.transaction() as conn:
                current=runtime.current(conn,pid)
                runtime.note(conn,pid,"build",dict(status="running",step=7,version=current["version"]))
                runtime.note(conn,pid,"delivery_request",dict(version=current["version"],checkpoint_id="a"*32))
        with patch("backend.development.runtime.check"), TestClient(self.make()) as c:
            self.wait_until(c,base+"/status","delivery_status","verified")
            c.get(base+"/results/report").raise_for_status()

    def test_ai_checkpoint_reuses_completed_model_responses_after_interruption(self):
        class Shutdown(BaseException):
            pass
        spec=agent.Spec(title="꽃집",purpose="상품 수량 선택",requirements=["더하기","빼기"],
            checks=[dict(action="click",target=k,value="",observe="count",expect="1",purpose=k+" 확인")
                    for k in ("add","remove")])
        code=agent.Code(html='<main>꽃집 <button id="add">더하기</button><output id="count">0</output></main>',
                        css="body{color:#222;background:#eee}",javascript="let n=0;add.onclick=()=>count.textContent=++n;",
                        changes="상품 수량 선택")
        checkpoint=self.path.parent/"checkpoint.json"
        model=dict(features=["꽃 상품"],audience="구매자",storage="test")
        goal=dict(topic="꽃집",original="꽃집",mode="LIVE")
        no_op=lambda *args: None
        with patch.object(agent,"ask",side_effect=[spec,code]) as ai, patch.object(agent,"test",side_effect=Shutdown):
            with self.assertRaises(Shutdown):
                agent.create(None,"demo",self.path.parent/"v1",model,goal,None,"수량 선택",no_op,no_op,checkpoint=checkpoint)
            self.assertEqual(ai.call_count,2)
        with patch.object(agent,"ask") as ai, patch.object(agent,"test",return_value=["브라우저 검사 통과"]):
            fixes,checks=agent.create(None,"demo",self.path.parent/"v2",model,goal,None,"수량 선택",
                                     no_op,no_op,checkpoint=checkpoint)
            ai.assert_not_called()
            self.assertEqual(fixes,[])
            self.assertEqual(checks,["브라우저 검사 통과"])

    def test_live_mount_keeps_customer_session_for_agenda_orders(self):
        root=self.make()
        live=self.make(live=True)
        root.state.live_app=live
        root.mount("/live",live)
        with TestClient(root) as c:
            runner=live.state.runner
            pid=runner.create_project("의류 쇼핑몰")["project_id"]
            from backend.commerce.store import ensure
            with runner.database.transaction() as db:
                runtime.note(db,pid,"mode","LIVE")
                ensure(db,pid,draft=True)
            path=f"/live/projects/{pid}/shop/api"
            response=c.post(path+"/signup",headers={"X-Office-Shop":"store"},
                            json=dict(email="live@example.test",name="테스트",password="test-password-268"))
            response.raise_for_status()
            self.assertIn(f"Path=/live/projects/{pid}/shop",response.headers["set-cookie"])
            self.assertEqual(c.get(path+"/orders").raise_for_status().json(),[])
