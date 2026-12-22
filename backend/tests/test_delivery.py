import hashlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import httpx
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app import create_app
from backend.development.brief import contract
from backend.development.design import Workspace
from backend.development.runtime import folder, plan
from backend.development.sourcing import comparison
from backend.research.agent import ResearchAgent
from backend.shared.contracts import UsageRecord
from backend.shared.demo import build_demo_handlers


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.app = create_app(db_path=Path(directory.name)/"isolated.db")
        self.client = self.enterContext(TestClient(self.app))

    def project(self, topic):
        pid=self.client.post("/projects",json={"prompt":topic}).json()["project_id"]
        base="/projects/"+pid
        brief=self.client.post(base+"/brief",json={"selected_idea":topic}).json()
        self.client.post(base+"/confirm",json={"candidate_id":"candidate-01"}).raise_for_status()
        self.assertEqual(self.client.get(base+"/evidence").json()["notes"]["brief"],brief)
        self.client.post(base+"/finance/approve",json={"choice":"final","approval_version":1}).raise_for_status()
        return base

    def test_contract_overrides_wrong_genre_and_preserves_unsupported(self):
        raw=dict(name="쿠키런 같은 웹 러닝 액션 게임",proposed={"kind":"dodge","lives":1},kind="shop",
                 price=1000,pitch="",audience="",features=[])
        actual=plan(raw,"",{})
        self.assertEqual((actual["kind"],actual["rules"]["lives"]),("runner",3))
        self.assertEqual(plan(dict(raw,name="바둑 게임"),"",{})["kind"],"unsupported")
        self.assertEqual(plan(dict(raw,name="여성복 의류 쇼핑몰"),"",{})["kind"],"apparel")
        self.assertEqual(contract("게임을 만들어서 웹에서 수익을 낼레")["kind"],"runner")
        self.assertEqual(contract("옷을 창업을 할레")["kind"],"apparel")
        self.assertEqual(contract("카페에서 영어 퀴즈 게임")["kind"],"unsupported")
        self.assertEqual(contract("카페에서 영어 퀴즈 게임",True)["kind"],"quiz")
        self.assertEqual(contract("게임 개발 학원")["kind"],"school")

    def test_sourcing_evidence_only(self):
        source=dict(title="여성복 도매 조건",source_id="S3",url="https://vendor.example/start",
                    evidence="최소 주문 3장. 주문 후 2일 이내 출고합니다.")
        rows=comparison([source,source,dict(source,url="javascript:alert()")])
        self.assertEqual(len(rows),1)
        self.assertIn("3장",rows[0]["excerpts"]["최소 주문"])
        self.assertEqual(rows[0]["excerpts"]["도매 단가"],"미확인")
        self.assertEqual(rows[0]["id"],"S3")

    def test_catalog_rechecks_and_private_material_is_separate(self):
        base=self.project("남성복 옷가게 창업")
        dev=base+"/development"
        initial=self.client.get(dev).json()
        self.assertEqual(initial["kind"],"apparel")
        self.assertTrue(initial["verified"])
        self.assertFalse(self.client.get(base+"/evidence").json()["notes"]["sourcing"]["rows"])
        doc=ZipFile(io.BytesIO(self.client.get(dev+"/sourcing").content))
        self.assertIn("초도 사입",doc.read("inquiry.txt").decode("utf8"))
        params=dict(version=1,brand="NOL",products=[dict(name="셔츠",color="오트",stock=[0,0,-1],price=11000)])
        self.assertEqual(self.client.post(dev+"/catalog",json=params).status_code,422)
        params["products"][0]["stock"]=[0,0,0]
        updated=self.client.post(dev+"/catalog",json=params).json()
        self.assertEqual(updated["version"],2)
        self.assertEqual(self.client.post(dev+"/catalog",json=params).status_code,409)
        public=ZipFile(io.BytesIO(self.client.get(dev+"/source").content))
        self.assertEqual(public.namelist(),["index.html"])
        self.assertNotIn("도매",public.read("index.html").decode("utf8"))
        self.assertEqual(hashlib.sha256(public.read("index.html")).hexdigest(),updated["digest"])

    def test_failed_check_blocks_delivery_and_retry_recovers(self):
        with patch("backend.development.runtime.check",side_effect=ValueError("failed")) as verify:
            base=self.project("온라인 쇼핑몰")
            self.assertEqual(verify.call_count,2)
            state=self.client.get(base+"/status").json()
            self.assertEqual(state["status"],"completed")
            self.assertEqual(state["delivery_status"],"failed")
            self.client.get(base+"/results/report").raise_for_status()
            self.client.get(base+"/evidence").raise_for_status()
            self.assertEqual(self.client.get(base+"/prototype").status_code,409)
            self.assertEqual(verify.call_count,2)
        self.client.post(base+"/development/retry",headers={"X-Office-Action":"develop"},json={"version":0}).raise_for_status()
        self.assertTrue(self.client.get(base+"/development").json()["verified"])

    def test_revision_failure_keeps_last_reviewed_file(self):
        base=self.project("30초 달리기 게임")
        dev=base+"/development"
        old=self.client.get(base+"/prototype").content
        self.assertIn("노을 특급",old.decode())
        self.assertNotIn("소행성",old.decode())
        with patch("backend.development.runtime.check",side_effect=ValueError()):
            response=self.client.post(dev+"/revise",json={"version":1,"request":"목숨 4개"})
            self.assertEqual(response.status_code,409)
        self.assertEqual(self.client.get(base+"/prototype").content,old)
        self.assertEqual(self.client.get(dev).json()["version"],1)
        self.assertEqual(self.client.get(base+"/status").json()["development"]["status"],"completed")

    def test_release_requires_exact_bytes_explicit_action_and_public_verification(self):
        base=self.project("간단한 웹게임")
        dev=base+"/development"
        info=self.client.get(dev).json()
        html=self.client.get(base+"/prototype").content
        params=dict(version=info["version"],digest=info["digest"],action="publish")
        headers={"X-Office-Action":"release"}
        url=dev+"/release"
        self.assertEqual(self.client.post(url,json=params).status_code,403)
        self.assertEqual(self.client.post(url,json=dict(params,version=2),headers=headers).status_code,409)
        with patch.dict(os.environ,NETLIFY_AUTH_TOKEN=""):
            self.assertEqual(self.client.post(url,json=params,headers=headers).status_code,409)
        calls=[]
        def handle(req):
            calls.append(req)
            if req.method=="GET":
                self.assertNotIn("Authorization",req.headers)
                return httpx.Response(200,content=html)
            if req.url.path.endswith("sites"):
                return httpx.Response(201,json={"id":"1234","name":"office-sample"})
            z=ZipFile(io.BytesIO(req.content))
            self.assertEqual(z.namelist(),["index.html"])
            self.assertEqual(z.read("index.html"),html)
            return httpx.Response(201,json={"id":"5678"})
        client=httpx.Client
        def mock_client(**kwargs):
            return client(transport=httpx.MockTransport(handle),**kwargs)
        with patch.dict(os.environ,NETLIFY_AUTH_TOKEN="not-a-real-token"),patch("backend.development.publish.httpx.Client",side_effect=mock_client):
            with patch("backend.development.publish.verify",return_value=False):
                self.assertEqual(self.client.post(url,json=params,headers=headers).json()["status"],"pending")
                self.assertEqual(self.client.post(url,json=params,headers=headers).status_code,409)
            verified=self.client.post(url,json=dict(params,action="verify"),headers=headers).json()
            self.assertEqual(verified["status"],"published")
            self.assertEqual(self.client.get("/projects").json()["projects"][0]["delivery_label"],"웹 공개 완료")
            self.assertEqual(self.client.post(url,json=params,headers=headers).json(),verified)
            self.assertEqual(len(calls),3)
            (folder(self.app.state.database,base.split("/")[-1],info["version"])/"index.html").write_bytes(b"changed")
            self.assertEqual(self.client.post(url,json=params,headers=headers).status_code,409)

    def test_portfolio_and_external_button_are_reviewed(self):
        base=self.project("가죽 공예 작가 개인 홈페이지")
        dev=base+"/development"
        self.assertEqual(self.client.get(dev).json()["kind"],"portfolio")
        changes=dict(version=1,brand="작업실",headline="제품을 소개합니다",intro="가죽 공예 작가",services=["가방 제작"])
        first=self.client.post(dev+"/profile",json=changes)
        first.raise_for_status()
        self.assertIn("가방 제작",self.client.get(base+"/prototype").text)
        self.assertEqual(first.json()["version"],2)
        link=dict(version=2,url="javascript:alert(1)",label="문의")
        self.assertEqual(self.client.post(dev+"/link",json=link).status_code,422)
        updated=self.client.post(dev+"/link",json=dict(link,url="https://example.org/shop"))
        updated.raise_for_status()
        self.assertEqual(updated.json()["version"],3)
        self.assertIn('href="https://example.org/shop"',self.client.get(base+"/prototype").text)
        self.assertNotIn('id="outbound"',self.client.get(base+"/prototype?version=2").text)

    def test_generated_workspace_rejects_invalid_calculation(self):
        with self.assertRaises(ValidationError):
            Workspace(title="사입장",intro="비용 기록",entry="주문",unit="원",operation="product",
                      columns=[{"label":"날짜","type":"date","choices":[]},{"label":"금액","type":"number","choices":[]}])

    def test_reopening_a_generated_app_does_not_call_designer(self):
        base=self.project("공방 재료 기록")
        dev=base+"/development"
        with patch("backend.development.design.design") as model:
            info=self.client.get(dev).json()
            self.client.get(base+"/evidence").raise_for_status()
            self.assertEqual(info["kind"],"workspace")
            self.assertTrue(info["verified"])
            self.assertEqual(self.client.get(dev).json()["version"],1)
            model.assert_not_called()

    def test_live_designer_records_usage_and_reading_does_not_repeat_call(self):
        handlers=build_demo_handlers()
        mock_research=handlers["research"]
        class LocalResearch(ResearchAgent):
            def research(self, agent_input):
                return mock_research(agent_input)
        handlers["research"]=LocalResearch(search=None,openai_api_key="mock").research
        db=self.app.state.database.path.with_name("live.db")
        app=create_app(db_path=db,handlers=handlers,live_mode=True)
        spec=Workspace(title="공방 재료비",intro="입고량과 단가로 총액을 구합니다.",entry="입고",unit="원",operation="product",
                       columns=[{"label":"입고량","type":"number","choices":[]},{"label":"단가","type":"number","choices":[]}])
        with TestClient(app) as client,patch("openai.OpenAI") as model,patch.object(ResearchAgent,"from_env") as agent:
            model.return_value.models.list.return_value=[type("Model",(),{"id":"gpt-6-luna"})()]
            agent.return_value._structured_call.return_value=(spec,(UsageRecord(model_id="gpt-6-luna",status="completed"),))
            base="/projects/"+client.post("/projects",json=dict(prompt="공방 재료 입출고 기록")).json()["project_id"]
            client.post(base+"/confirm",json=dict(candidate_id="candidate-01")).raise_for_status()
            client.post(base+"/finance/approve",json=dict(choice="final",approval_version=1)).raise_for_status()
            self.assertEqual(client.get(base+"/development").json()["engine"],"structured")
            self.assertIn("공방 재료비",client.get(base+"/prototype").text)
            self.assertEqual(client.get(base+"/usage").json()["total"]["call_count"],1)
            client.get(base+"/evidence").raise_for_status()
            agent.return_value._structured_call.assert_called_once()
