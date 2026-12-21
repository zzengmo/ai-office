import json
import os
import unittest
from unittest.mock import patch, MagicMock
from demo import sample, ExampleModel
from backend import finance
from backend.finance.cost_search import lookup, plan, research_with_costs


class CostTests(unittest.TestCase):
    def setUp(self):
        self.ex = sample()
        self.ctx = self.ex["context"]
        self.ctx["previous_results"]["strategy"] = {"summary":"test","data":self.ex["strategy"]}
        self.info = self.ctx["input"]

    def test_request(self):
        self.info["selected_idea"] = "동네 카페"
        before = self.info["prompt"]
        got = research_with_costs(self.ctx, lambda c: c["input"]["prompt"])
        self.assertIn("식재료", got)
        self.assertIn("메뉴 판매가", got)
        self.assertEqual(self.info["prompt"], before)
        self.assertIn("택배비", str(plan({"selected_idea":"쇼핑몰"})))

    def test_missing_key(self):
        with patch.dict(os.environ, {"TAVILY_API_KEY":""}):
            self.assertIn("미설정", lookup(self.info)[1][0])
            with self.assertRaises(RuntimeError):
                lookup(self.info, mode="required")

    def test_api(self):
        with patch.dict(os.environ, {"TAVILY_API_KEY":"example"}), patch("backend.strategy.search.urlopen") as url:
            url.return_value.__enter__.return_value.read.return_value = json.dumps({"results":[
                {"url":"https://example.org/cost", "content":"예시 요금"},
                {"url":"file:///wrong", "content":"제외"}]}).encode()
            data, notes = lookup(self.info)
            self.assertEqual(len(data), 1)
            self.assertFalse(notes)
            self.assertEqual(url.call_count, 2)
            self.assertEqual([json.loads(c.args[0].data)["query"] for c in url.call_args_list], plan(self.info)[1:])

    def test_citations(self):
        self.ex["finance"]["assumptions"] = ["서버 비용 참고 [F1]", "나머지 [추정]"]
        model = ExampleModel(tool_name="Finance", answer=self.ex["finance"])
        search = MagicMock(return_value=[{"url":"https://example.org/cost","content":"모의 자료"}])
        d = finance.run(self.ctx, model=model, search=search)["data"]
        self.assertIn("[F1] https://example.org/cost", d["assumptions"])
        self.assertEqual(d["profit_krw"],500000)
        self.assertEqual(search.call_count,2)
        with self.assertRaisesRegex(ValueError, "출처"):
            finance.run(self.ctx, model=model, search=lambda q: [])

    def test_partial(self):
        search = MagicMock(side_effect=[TimeoutError(), [{"url":"https://example.org/fee","content":"fee"}]])
        refs, notes = lookup(self.info, search)
        self.assertEqual(len(refs),1)
        self.assertIn("고정비 검색 실패", notes[0])
