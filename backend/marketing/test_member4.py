from unittest import TestCase
from unittest.mock import Mock
from . import run, MODEL_ID, Proposal
from .demo import draft,sample
from .. import report


class TestMarketing(TestCase):
    def setUp(self):
        self.ctx=sample()
        self.prev=self.ctx["previous_results"]
        self.model=Mock(model_name=MODEL_ID)
        self.raw=draft()

    def execute(self):
        self.model.with_structured_output.return_value.invoke.return_value=Proposal.model_validate(self.raw)
        return run(**self.ctx,model=self.model)

    def test_report(self):
        self.prev["discover"]=dict(summary="후보",data={"hidden":"초기후보"})
        self.prev["marketing"]=self.execute()
        self.ctx.update(model_id=None)
        result=report.run(self.ctx)
        self.assertEqual(set(result),{"summary","data"})
        self.assertEqual(len(result["data"]["sections"]),7)
        self.assertNotIn("초기후보",str(result))
        self.assertIn("500000",result["data"]["markdown"])
        self.prev["marketing"]["data"]["monthly_budget_krw"]=1
        self.assertRaises(ValueError,report.run,self.ctx)

    def test_budget(self):
        self.ctx=sample(99999)
        self.assertRaises(ValueError,self.execute)

    def test_missing_limit(self):
        self.prev["finance"]["data"].update(fixed_costs=[], cost_krw=200000,
            profit_krw=800000, break_even_customers=0)
        self.assertRaises(ValueError,self.execute)
        self.raw["data"]["channels"].pop()
        self.assertEqual(self.execute()["data"]["monthly_budget_krw"],0)

    def test_multiple(self):
        self.prev["finance"]["data"]["fixed_costs"][1:] = [
            dict(name="marketing",amount_krw=50000)] * 2
        self.assertEqual(self.execute()["data"]["monthly_budget_krw"],100000)

    def test_bad_money(self):
        for x in [-1, True, 0.3, "100"]:
            self.raw["data"]["channels"][0]["budget_krw"]=x
            self.assertRaises(ValueError,self.execute)

    def test_sources(self):
        self.raw["data"]["source_ids"]=["D1"]
        self.assertRaises(ValueError,self.execute)
        self.raw["data"]["source_ids"]=["S1"]
        self.assertRaises(ValueError,self.execute)
        url="https://example.org/test?a=3"
        self.prev["research"]["data"]["sources"]=[dict(source_id="S1",title="test",url=url,evidence="sample",retrieved_at="2026-01-01T00:00:00Z")]
        self.prev["marketing"]=self.execute()
        self.assertIn(url,report.run(dict(self.ctx,model_id=None))["data"]["markdown"])

    def test_model(self):
        self.ctx["model_id"]="other"
        self.assertRaises(ValueError,self.execute)
        self.model.with_structured_output.assert_not_called()

    def test_duplicate_channel(self):
        channels = self.raw["data"]["channels"]
        channels[1]["name"] = " 교내게시판 "
        self.assertRaises(ValueError,self.execute)

    def test_unallocated(self):
        self.ctx = sample(120000)
        self.assertIn("20,000원", str(self.execute()["data"]["limitations"]))

    def test_quality_feedback(self):
        data = self.raw["data"]
        data["ad_copy"] = ["신청하세요!", "신청하세요."]
        data["kpis"] = [dict(name="신청률",target="10%",measurement="웹 분석")]
        notes = str(self.execute()["data"]["limitations"])
        for hint in ["시안 두 개", "집계 기간", "분모"]:
            self.assertIn(hint, notes)

    def test_input_unchanged(self):
        from copy import deepcopy
        original = deepcopy(self.ctx)
        self.execute()
        self.assertEqual(self.ctx, original)

    def test_incremental_customers(self):
        notes = str(self.execute()["data"]["limitations"])
        self.assertIn("최소 13명", notes)
        self.assertIn("8,000원", notes)

    def test_zero_margin(self):
        self.prev["finance"]["data"].update(price_krw=2000, revenue_krw=200000,
            profit_krw=-300000, break_even_customers=None)
        notes = str(self.execute()["data"]["limitations"])
        self.assertIn("0원 이하", notes)
        self.assertIn("전략과 재무", notes)

    def test_no_ad_spend(self):
        self.raw["data"]["channels"].pop()
        self.assertNotIn("회수하려면", str(self.execute()["data"]["limitations"]))

    def test_impossible_rate(self):
        self.raw["data"]["kpis"] = [dict(name="예약 전환율",target="월 120%",measurement="예약자 / 방문자")]
        self.assertIn("0~100%", str(self.execute()["data"]["limitations"]))

    def test_relative_growth(self):
        self.raw["data"]["kpis"] = [dict(name="신청률",target="전월 대비 120% 증가",measurement="신청자 / 방문자")]
        self.assertNotIn("0~100%", str(self.execute()["data"]["limitations"]))

    def test_period_without_goal(self):
        self.raw["data"]["kpis"][0]["target"]="4주 동안 개선"
        self.assertIn("수치", str(self.execute()["data"]["limitations"]))

    def test_unknown_citation(self):
        self.raw["data"]["channels"][0]["plan"]+=" [S91]"
        self.assertRaises(ValueError,self.execute)

    def test_missing(self):
        del self.prev["strategy"]
        self.assertRaises(ValueError,self.execute)


    def test_long_evidence(self):
        from .campaign.checks import evidence_excerpt
        text = "앞" * 700 + "운동화 수선" + "뒤" * 800 + "표본 제한"
        excerpt = evidence_excerpt(text, "운동화 수선")
        self.assertIn("운동화 수선", excerpt)
        self.assertTrue(excerpt.endswith("표본 제한"))
        self.assertLessEqual(len(excerpt), 400)
        self.assertEqual(evidence_excerpt("원문", ""), "원문")

    def test_nested_citations(self):
        for key in ["target", "measurement"]:
            self.raw["data"]["kpis"][0][key] = "분석 [ S1 / D2 ]"
            self.assertRaises(ValueError, self.execute)
            self.raw = draft()

    def test_ad_claims(self):
        self.raw["data"]["ad_copy"][0] = "100% 합격 보장 https://example.org"
        notes = str(self.execute()["data"]["limitations"])
        self.assertIn("시안 1의 링크", notes)
        self.assertIn("보장·비교", notes)

    def test_empty_evidence(self):
        self.prev["research"]["data"]["sources"] = [dict(source_id="S1", title="test",
            url="https://example.org", evidence="", retrieved_at="2026-01-01T00:00:00Z")]
        self.raw["data"]["source_ids"] = ["S1", "S1"]
        data = self.execute()["data"]
        self.assertEqual(data["source_ids"], ["S1"])
        self.assertIn("근거 본문", str(data["limitations"]))

    def test_inconsistent_finance_never_calls_model(self):
        for key in ("revenue_krw", "profit_krw", "cost_krw", "break_even_customers"):
            with self.subTest(key=key):
                request = sample()
                request["previous_results"]["finance"]["data"][key] += 1
                with self.assertRaisesRegex(ValueError, key):
                    run(request, model=self.model)
        self.model.with_structured_output.assert_not_called()

    def test_wrong_model_instance(self):
        self.model.model_name = "not-luna"
        self.assertRaises(ValueError, self.execute)
        self.model.with_structured_output.assert_not_called()

    def test_callback_and_failure(self):
        chain = self.model.with_structured_output.return_value
        chain.invoke.side_effect = TimeoutError("test")
        config = {"callbacks": []}
        with self.assertRaises(TimeoutError):
            run(self.ctx, model=self.model, config=config)
        chain.invoke.assert_called_once()
        self.assertIs(chain.invoke.call_args.kwargs["config"], config)

    def test_missing_response(self):
        self.model.with_structured_output.return_value.invoke.return_value = None
        with self.assertRaisesRegex(ValueError, "형식"):
            run(self.ctx, model=self.model)

    def test_empty_campaign(self):
        self.raw["data"]["campaigns"] = []
        self.assertRaises(ValueError, self.execute)

    def test_exact_output_keys(self):
        result = self.execute()
        self.assertEqual(set(result), {"summary", "data"})
        self.assertEqual(set(result["data"]), set(
            "persona brand_message channels monthly_budget_krw campaigns ad_copy kpis source_ids limitations".split()))
        self.prev["marketing"] = result
        report_result = report.run(dict(self.ctx, model_id=None))
        data = report_result["data"]
        self.assertEqual(set(data), {"title","sections","markdown","source_ids","limitations"})
        for part in data["sections"]:
            self.assertEqual(set(part), {"heading","body"})
            self.assertIn(part["body"], data["markdown"])

    def test_saved_reference(self):
        self.prev["marketing"] = self.execute()
        self.prev["marketing"]["data"]["campaigns"][0]["content"] += " [D1]"
        self.assertRaises(ValueError, report.run, dict(self.ctx, model_id=None))

    def test_paid_stop(self):
        self.assertIn("중단 조건", str(self.execute()["data"]["limitations"]))
        self.raw["data"]["channels"][1]["plan"] += " 한도 도달 시 중단"
        self.assertNotIn("중단 조건", str(self.execute()["data"]["limitations"]))

    def test_organic_focus(self):
        from .inputs import Request
        from .campaign.checks import decision_context
        prev = Request.model_validate(sample(0)).previous_results
        self.assertIn("유료 광고 없이", decision_context(prev)["focus"])

    def test_research_focus(self):
        from .inputs import Request
        from .campaign.checks import decision_context
        prev = Request.model_validate(sample()).previous_results
        self.assertIn("근거가 부족", decision_context(prev)["focus"])

    def test_repeated_plan(self):
        ch = self.raw["data"]["channels"]
        ch[1]["plan"] = ch[0]["plan"]
        self.assertIn("반복", str(self.execute()["data"]["limitations"]))

    def test_matrix(self):
        from .preflight import inspect
        for price in [0, 1, 2000, 2001, 15000, 1000000]:
            for count in [0, 1, 29, 100]:
                for budget in [0, 1, 99999, 100000, 5000000]:
                    with self.subTest(price=price,count=count,budget=budget):
                        self.ctx = sample(budget)
                        prev = self.ctx["previous_results"]
                        margin = price-2000
                        fixed = 200000+budget
                        revenue = price*count
                        cost = fixed+2000*count
                        prev["finance"]["data"].update(price_krw=price, monthly_customers=count,
                            revenue_krw=revenue,cost_krw=cost,profit_krw=revenue-cost,
                            break_even_customers=-(-fixed//margin) if margin>0 else None)
                        self.ctx["input"].update(budget_krw=None,target_customer=None)
                        self.raw["data"]["channels"][1]["budget_krw"]=budget
                        prev["marketing"]=self.execute()
                        self.ctx["model_id"]=None
                        self.assertIn("report",inspect(self.ctx))

    def test_file_formats(self):
        import json
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from .preflight import load_request, inspect
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"자료 1.json"
            for encoding in ("utf8","utf-8-sig","utf-16"):
                p.write_text(json.dumps(self.ctx,ensure_ascii=False),encoding=encoding)
                self.assertIn("marketing",inspect(load_request(p)))
            for text in ('{"a":0,"a":1}', '{"a":NaN}', '[]', '{'):
                p.write_text(text,encoding="utf8")
                self.assertRaises(ValueError,load_request,p)

    def test_reject_invalid_url_before_call(self):
        self.prev["research"]["data"]["sources"]=[dict(source_id="S1",title="x",
            url="https://example.org:999999",evidence="x",retrieved_at="2026-01-01T00:00:00Z")]
        with self.assertRaisesRegex(ValueError,"sources.0.url"):
            self.execute()
        self.model.with_structured_output.assert_not_called()

    def test_diagnostics(self):
        from .preflight import inspect,explain
        self.prev["finance"]["data"]["fixed_costs"][0]["amount_krw"]="private-string"
        try:
            inspect(self.ctx)
        except ValueError as exc:
            self.assertIn("previous_results.finance.data.fixed_costs.0.amount_krw",explain(exc))
            self.assertNotIn("private-string",explain(exc))
        else:
            self.fail("invalid amount accepted")
