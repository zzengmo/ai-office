import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from filelock import Timeout
from backend.app import create_app
from backend.shared.demo import build_demo_handlers
from backend.shorts import youtube
from backend.tests.member03.demo import sample, simulate


class StabilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "db.sqlite"

    def test_hazard_keeps_both_source_types(self):
        data = sample()
        data["context"]["previous_results"]["research"]["data"]["sources"] = [
            {"source_id":"S5", "url":"https://example.org", "evidence":"사례"}]
        data["extended"]["risks"][0]["source_ids"] = ["S5","T1","T1"]
        detail = {}
        result = simulate(data, detail)["strategy"]["data"]
        for rows in (detail["risks"], result["risks"]):
            self.assertIn(["S5","T1"], [r["source_ids"] for r in rows])
        self.assertIn("S5", result["source_ids"])

    def test_reject_unknown_hazard(self):
        data = sample()
        data["extended"]["risks"][0]["source_ids"] = ["T99"]
        with self.assertRaisesRegex(ValueError, "출처"):
            simulate(data)

    def test_interrupted_task_and_owner(self):
        app = create_app(db_path=self.path)
        with TestClient(app):
            runner = app.state.runner
            pid = runner.create_project("재시작")["project_id"]
            runner._claim_next_task(pid)
            with self.assertRaises(Timeout):
                with TestClient(create_app(db_path=self.path)):
                    self.fail("second owner")
        with TestClient(create_app(db_path=self.path)) as c:
            path = "/projects/" + pid
            self.assertEqual(c.get(path+"/status").json()["status"], "failed")
            self.assertEqual(c.post(path+"/retry").status_code, 200)
            self.assertEqual(c.get(path+"/status").json()["status"], "awaiting_confirmation")

    def test_invalid_amounts_and_approval_guard(self):
        with TestClient(create_app(db_path=self.path)) as c:
            pid = c.post("/projects",json=dict(prompt="한글")).json()["project_id"]
            path = "/projects/"+pid
            for value in [True, -1, "1,00", 0.5, 10**15]:
                self.assertEqual(c.post(path+"/confirm",json=dict(candidate_id="candidate-01",budget_krw=value)).status_code,422)
            c.post(path+"/confirm",json=dict(candidate_id="candidate-01",budget_krw=0)).raise_for_status()
        with TestClient(create_app(db_path=self.path)) as c:
            self.assertEqual(c.get(path+"/status").json()["status"],"awaiting_finance_approval")
            self.assertEqual(c.post(path+"/finance/approve",json=dict(choice="final",approval_version=99)).status_code,409)

    def test_shorts_idempotency_and_statistics(self):
        def fake_render(folder, lines, title):
            (folder / "short.mp4").write_bytes(b"test")
            (folder / "captions.srt").write_text("caption")
            return 14

        app = create_app(db_path=self.path, live_mode=True, handlers=build_demo_handlers())
        headers = {"X-Office-Action":"shorts"}
        with TestClient(app) as c, patch("openai.OpenAI") as model:
            model.return_value.models.list.return_value = [type("Model", (), {"id":"gpt-6-luna"})()]
            base = "/projects/"+c.post("/projects",json={"prompt":"소상공인"}).json()["project_id"]
            c.post(base+"/confirm",json={"candidate_id":"candidate-01"}).raise_for_status()
            c.post(base+"/finance/approve",json={"choice":"final"}).raise_for_status()
            path = base+"/shorts"
            script = c.get(path).json()["suggestion"]
            self.assertEqual(c.post(path+"/render",json=script).status_code,403)
            with patch("backend.shorts.render",side_effect=fake_render) as renderer:
                for _ in range(2):
                    response = c.post(path+"/render",json=script,headers=headers)
                    response.raise_for_status()
                    rev = response.json()["revision"]
                renderer.assert_called_once()
            self.assertEqual(c.get(path+"/media/"+rev+"/short.mp4").content,b"test")
            payload = {"revision":rev,"visibility":"private"}
            with patch.object(youtube,"TOKEN",self.path), patch.object(youtube,"service") as service:
                videos = service.return_value.videos.return_value
                videos.insert.return_value.execute.return_value = {"id":"test123"}
                videos.list.return_value.execute.return_value = {"items":[{"statistics":{"viewCount":"120"}}]}
                for expected in (200,409):
                    self.assertEqual(c.post(path+"/upload",json=payload,headers=headers).status_code,expected)
                videos.insert.assert_called_once()
                self.assertEqual(videos.insert.call_args.kwargs["body"]["status"]["privacyStatus"],"private")
                stats = c.post(path+"/stats",headers=headers).json()["stats"]
                self.assertEqual(stats["viewCount"],120)
                self.assertIsNone(stats["likeCount"])

    def test_research_repair_tracks_each_attempt(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from backend.research.agent import ResearchAgent
        from backend.shared.contracts import ResearchData, StageFailure

        agent = ResearchAgent(search=None, openai_api_key="fixture")
        result = ResearchData(business_name="예시",problem="검증",solution="조사")
        raw = SimpleNamespace(usage_metadata={"input_tokens":7,"output_tokens":4})
        invalid = dict(parsed=None,raw=raw)
        with patch("langchain_openai.ChatOpenAI"), patch("langchain_core.prompts.ChatPromptTemplate.from_messages") as template:
            chain = MagicMock()
            template.return_value.__or__.return_value = chain
            chain.invoke.side_effect = [invalid, dict(parsed=result,raw=raw), invalid, invalid]
            kwargs = dict(model_id="gpt-6-luna", reasoning_effort="low",
                          system_prompt="검토",user_prompt="서비스")
            parsed, logs = agent._structured_call(ResearchData,**kwargs)
            self.assertEqual(parsed,result)
            self.assertEqual([r.status for r in logs],["failed","completed"])
            with self.assertRaises(StageFailure) as failure:
                agent._structured_call(ResearchData,**kwargs)
            self.assertEqual(len(failure.exception.usage),2)
            self.assertEqual(chain.invoke.call_count,4)

    def test_budget_feedback_only_one_extra_pass(self):
        from backend.strategy.feedback import start, examples
        from backend.finance.loop import Alternatives, Review, Revision
        attempts = []

        def respond(role, prompt, schema, payload):
            if schema is Alternatives:
                plans = examples()
                if attempts:
                    plans[0].startup = 500
                attempts.append(1)
                return Alternatives(options=plans)
            if schema is Review:
                return Review(concern="자금", request="점검", decision="hold")
            option = examples()[0]
            option.startup = 500
            return Revision(proposal=option,reason="동일 조건")

        ctx = sample()["context"]
        ctx["input"]["budget_krw"] = 1000
        reviewed = start(ctx,{"data":sample()["strategy"]},{},False,respond)
        self.assertEqual(len(attempts),2)
        self.assertEqual(reviewed["selected"]["gap"],0)

    def test_marketing_repair_respects_approved_budget(self):
        from backend.marketing import run, MODEL_ID, Proposal
        from backend.marketing.demo import draft, sample as request
        bad = draft()
        bad["data"]["channels"][0]["budget_krw"] = 1000000000
        with patch("backend.marketing.ChatOpenAI") as model:
            model.return_value.model_name = MODEL_ID
            chain = model.return_value.with_structured_output.return_value
            chain.invoke.side_effect = [Proposal.model_validate(bad), Proposal.model_validate(draft())]
            result = run(request())
            self.assertEqual(chain.invoke.call_count,2)
            self.assertLess(result["data"]["monthly_budget_krw"],1000000000)

    def test_cross_team_price_mismatch_stops_marketing(self):
        from backend.shared.contracts import AgentInput
        from backend.marketing.demo import sample as request
        ctx = request()
        ctx["previous_results"]["strategy"]["data"]["pricing_assumptions"]["price_krw"] = 9999999
        item = AgentInput(task_key="marketing", **ctx)
        with self.assertRaisesRegex(ValueError,"단가"):
            create_app(db_path=self.path).state.runner._validate_input(item)
