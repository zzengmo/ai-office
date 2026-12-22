"""Product acceptance, income scenarios, tools and revision safeguards."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.development import agent
from backend.development.brief import contract
from backend.development.runtime import folder, plan
from backend.finance.games import defaults, breakdown, scenario
from backend.finance.loop import Option, score, rank
from backend.shared.demo import build_demo_handlers
from backend.research.agent import ResearchAgent
from backend.shared.contracts import UsageRecord


class ToolOfficeTests(unittest.TestCase):
    def setup_office(self,live=False):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        handlers=build_demo_handlers()
        if live:
            demo=handlers["research"]
            class Research(ResearchAgent):
                def research(self,item):
                    return demo(item)
            handlers["research"]=Research(search=None,openai_api_key="mock").research
            model=self.enterContext(patch("openai.OpenAI"))
            model.return_value.models.list.return_value=[type("Model",(),{"id":"gpt-6-luna"})()]
        self.app=create_app(db_path=Path(tmp.name)/"example.db",handlers=handlers,live_mode=live)
        self.c=self.enterContext(TestClient(self.app))

    def begin(self,topic):
        self.base="/projects/"+self.c.post("/projects",json={"prompt":topic}).json()["project_id"]
        self.c.post(self.base+"/confirm",json={"candidate_id":"candidate-01","budget_krw":100000}).raise_for_status()

    def approve(self,terms=None):
        response=self.c.post(self.base+"/finance/approve",json=dict(choice="final",approval_version=1,terms=terms))
        response.raise_for_status()

    def test_new_game_and_general_routes(self):
        for topic in ["메이플 키우기 웹게임","자동 전투와 보스전이 있는 방치형 RPG","방치형 게임"]:
            self.assertEqual(contract(topic,True)["kind"],"idle")
        self.assertEqual(contract("육각형 타일 퍼즐 게임",True)["kind"],"custom")
        self.assertEqual(contract("반려견 산책 경로 점수 계산기",True)["kind"],"custom")
        self.assertEqual(contract("장기 게임",False)["kind"],"unsupported")
        self.assertEqual(contract("여성 의류 쇼핑몰",True)["kind"],"apparel")

    def test_game_scenario_inputs(self):
        a=defaults("무료 웹게임")
        self.assertEqual(breakdown(a),dict(ads=27000,purchases=0,price=270,revenue=27000,cost=30000,profit=-3000,breakeven=112))
        a=a.model_copy(update={"dau":500,"payers_per_thousand":10})
        self.assertEqual(breakdown(a)["profit"],205000)
        self.assertEqual(scenario(a)["rows"][2]["dau"],1000)
        self.assertIsNone(breakdown(defaults("광고 없는 게임"))["breakeven"])

    def test_unknown_costs_cannot_win_on_zeros(self):
        o=Option(name="미산정",price=0,customers=0,fixed=[],unit=0,startup=None,
                 action="검토",basis="미확인",tradeoff="보류",market=3,growth=3)
        empty=score(o,100000,1)
        self.assertEqual(empty["score"],0)
        self.assertFalse(empty["eligible"])
        from backend.finance.assumptions import FixedCost
        o.fixed=[FixedCost(name="서버",amount_krw=13000)]
        self.assertGreater(rank(score(o,100000,1)),rank(empty))

    def test_desk_script_syntax(self):
        if not shutil.which("node"):
            self.skipTest("Node unavailable")
        for name in ("desk","home"):
            text=(Path(__file__).parents[1]/(name+".html")).read_text("utf8")
            script=text.split("<script>")[1].split("</script>")[0]
            subprocess.run(["node","--check"],input=script.encode(),timeout=10,check=True)

    def test_template_override_is_explicit_and_live_only(self):
        self.setup_office(True)
        topic="반려동물 카페"
        self.base="/projects/"+self.c.post("/projects",json={"prompt":topic}).json()["project_id"]
        predicted=self.c.post(self.base+"/brief",json={"selected_idea":topic,"ai_code":True}).json()
        self.assertEqual(predicted["kind"],"custom")
        self.c.post(self.base+"/confirm",json={"candidate_id":"candidate-01","ai_code":True}).raise_for_status()
        self.assertEqual(self.c.get(self.base+"/evidence").json()["notes"]["brief"],predicted)
        with patch("backend.development.agent.create",side_effect=RuntimeError("dry run")) as code:
            self.approve()
            code.assert_called_once()
        self.assertEqual(self.c.get(self.base+"/status").json()["status"],"failed")

    def test_apparel_fallback_is_disclosed(self):
        self.setup_office()
        self.begin("후드티 의류몰")
        flow=self.c.get(self.base+"/finance/review").json()["flow"]
        self.assertIn("검증 전",flow["selected"]["option"]["basis"])
        self.assertEqual([v["option"]["customers"] for v in flow["options"]],[5,15,30])
        self.assertEqual(flow["review"]["final"]["rows"][2]["profit_krw"],85000)

    def test_idle_approval_tools_and_revision(self):
        self.setup_office()
        self.begin("방치형 RPG 웹게임")
        flow=self.c.get(self.base+"/finance/review").json()["flow"]
        self.assertEqual(flow["review"]["final"]["game"]["rows"][1]["profit"],-3000)
        terms=dict(game=dict(views=3,ecpm=3000,monthly_ratio=4,payers_per_thousand=10,spend=5000),
                   price=90000,customers=500,budget=100000,startup=None,fixed=30000,unit=0,marketing=0)
        preview=self.c.post(self.base+"/finance/preview",json=dict(choice="final",approval_version=1,terms=terms)).json()
        self.assertEqual(preview["rows"][2]["profit_krw"],205000)
        self.approve(terms)
        self.assertEqual(self.c.get(self.base+"/results/finance").json()["data"]["profit_krw"],205000)
        dev=self.base+"/development"
        info=self.c.get(dev).json()
        self.assertTrue(info["verified"])
        self.assertEqual(info["kind"],"idle")
        self.assertNotIn("메이플",self.c.get(self.base+"/prototype").text)
        self.assertEqual(self.c.post(dev+"/revise",json=dict(request="골드 100배",version=1)).status_code,422)
        self.assertTrue(self.c.get(self.base+"/shorts").json()["recordable"])
        roles=self.c.get(self.base+"/operations").json()
        self.assertEqual([len(d["jobs"]) for d in roles["teams"]],[5,5,5])
        self.assertEqual(roles["log"][-1]["event"],"검수본 저장")
        self.assertEqual(self.c.post(dev+"/code",json={"version":1,"request":"수정"}).status_code,403)
        self.assertEqual(self.c.post(dev+"/code",headers={"X-Office-Action":"develop"},json={"version":1,"request":"수정"}).status_code,409)

    def test_generated_app_fails_repairs_persists_and_limits(self):
        self.setup_office(True)
        self.begin("두 버튼으로 점수를 누적하는 퍼즐 게임")
        calls=[]
        def model(schema,**args):
            calls.append(schema)
            if schema is agent.Spec:
                output=agent.Spec(title="원석 기록",purpose="원석을 한 개씩 더하고 뺀다",requirements=["더하기","빼기"],
                    checks=[dict(action="click",target=k,value="",observe="num",expect=s,purpose=k+" 확인")
                            for k,s in [("plus","1"),("minus","0")]])
            else:
                js="let n=0;plus.onclick=()=>num.textContent=++n;minus.onclick=()=>num.textContent=--n;"
                if len(calls)==2:
                    js=js.replace("++n","n")
                else:
                    self.assertIn("error",args["user_prompt"])
                output=agent.Code(html='<h1>원석</h1><button id="plus">더하기</button><button id="minus">빼기</button><output id="num">0</output>',
                            css="body{background:white;font-size:18px}",javascript=js,changes="오류 수정")
            return output,(UsageRecord(model_id="gpt-6-luna",status="completed"),)
        with patch.object(ResearchAgent,"from_env") as factory:
            factory.return_value._structured_call.side_effect=model
            self.approve()
            state=self.c.get(self.base+"/status").json()
            self.assertEqual(state["status"],"completed",state["tasks"][-1])
            dev=self.base+"/development"
            info=self.c.get(dev).json()
            self.assertEqual(info["engine"],"agent")
            self.assertEqual(len(info["repairs"]),1)
            self.assertEqual(self.c.get(self.base+"/usage").json()["total"]["call_count"],3)
            self.c.get(self.base+"/evidence").raise_for_status()
            z=ZipFile(io.BytesIO(self.c.get(dev+"/source").content))
            self.assertEqual(set(z.namelist()),{"index.html","body.html","style.css","app.js","requirements.json"})
            self.assertIn('sandbox="allow-scripts"',z.read("index.html").decode())
            self.assertNotIn("allow-same-origin",z.read("index.html").decode())
            with patch.dict(os.environ,AI_OFFICE_MAX_CALLS="3"):
                r=self.c.post(dev+"/code",headers={"X-Office-Action":"develop"},json={"version":1,"request":"점수 기록 기능"})
                self.assertEqual(r.status_code,409)
                self.assertEqual(self.c.get(dev).json()["version"],1)
            self.assertEqual(len(calls),3)

    def test_publish_snapshot_is_opt_in_and_digest_bound(self):
        self.setup_office()
        self.begin("웹 가챠게임")
        self.approve()
        dev=self.base+"/development"
        info=self.c.get(dev).json()
        repo="org/examples"
        body=dict(version=1,digest=info["digest"],repository=repo)
        url=dev+"/github"
        headers={"X-Office-Action":"github"}
        with patch.dict(os.environ,AI_OFFICE_GITHUB_REPO=repo,AI_OFFICE_GITHUB_TOKEN="fake"),patch("backend.operations.httpx.put") as put:
            put.return_value.status_code=201
            put.return_value.json.return_value={"commit":{"sha":"abc"}}
            self.assertEqual(self.c.post(url,json=body).status_code,403)
            self.assertEqual(self.c.post(url,json=dict(body,version=2),headers=headers).status_code,409)
            for _ in range(2):
                self.assertEqual(self.c.post(url,json=body,headers=headers).json()["commit"],"abc")
            put.assert_called_once()

    def test_only_fixed_tools_and_project_data(self):
        for snippet in ("fetch('x')","eval('x')","window.parent.postMessage({})","localStorage.clear()"):
            with self.assertRaises(ValueError):
                agent.validate(agent.Code(html="<p>테스트용 화면입니다. 안전 확인</p>",css="body { background: green; }",
                                   javascript="const message='no external access';"+snippet,changes="시도"))
        with patch.dict(os.environ,OPENAI_API_KEY="test",TAVILY_API_KEY="test"):
            self.assertNotIn("OPENAI_API_KEY",agent.environment())
            self.assertNotIn("TAVILY_API_KEY",agent.environment())

