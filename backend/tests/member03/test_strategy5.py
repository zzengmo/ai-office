import unittest
from unittest.mock import Mock
from demo import sample, simulate, ExampleModel
from backend.strategy import run
from backend.strategy.business import Strategy


class StrategyTests(unittest.TestCase):
    def test_game_settings_reach_development_without_changing_finance_contract(self):
        example = sample()
        example["context"]["input"]["selected_idea"] = "우주선 장애물 회피 게임"
        rules = dict(kind="dodge", seconds=45, lives=3, points=5, difficulty="easy")
        example["extended"]["game_rules"] = rules
        details = {}
        result = simulate(example, details)
        self.assertEqual(details["game_rules"], rules)
        Strategy.model_validate(result["strategy"]["data"])

    def test_report_and_contract(self):
        details = {}
        result = simulate(sample(), details)["strategy"]
        Strategy.model_validate(result["data"])
        self.assertEqual(details["total"], 68)
        self.assertEqual(len(details["competitors"]), 2)
        self.assertEqual([r["day"] for r in details["roadmap"]], [30,60,90])
        self.assertEqual(details["risks"][0]["impact"], "높음")
        self.assertEqual(result["data"]["source_ids"], [])

    def test_missing_evidence(self):
        x = sample()
        x["extended"]["competitors"] = []
        for row in x["extended"]["ratings"]:
            row["refs"] = []
        search = Mock()
        details = {}
        run(x["context"], model=ExampleModel(tool_name="Plan", answer={**x["strategy"],**x["extended"]}),
            details=details, search=search, search_mode="off")
        search.assert_not_called()
        self.assertIsNone(details["total"])
        self.assertTrue(all(r["score"] is None for r in details["ratings"]))

    def test_bad_ref(self):
        x = sample()
        x["extended"]["competitors"][0]["refs"] = ["T99"]
        with self.assertRaisesRegex(ValueError,"출처"):
            simulate(x)

    def test_repeat_day(self):
        x = sample()
        x["extended"]["roadmap"][1]["day"] = 30
        with self.assertRaisesRegex(ValueError,"로드맵"):
            simulate(x)

    def test_search(self):
        x = sample()
        search = Mock(side_effect=x["demo_search"])
        info = {}
        run(x["context"], model=ExampleModel(tool_name="Plan", answer={**x["strategy"],**x["extended"]}),
            details=info, search=search, search_mode="required")
        self.assertEqual(search.call_count,2)
        self.assertIn("경쟁",search.call_args_list[0].args[0])
        self.assertIn("수요",search.call_args_list[1].args[0])
