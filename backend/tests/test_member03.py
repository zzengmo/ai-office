import unittest
from demo import sample, simulate
from backend.finance.calculation import calculate
from backend.finance.assumptions import Finance
from backend.strategy.business import Pricing


class Tests(unittest.TestCase):
    def test_flow(self):
        r = simulate(sample())
        d = r["finance"]["data"]
        self.assertEqual((d["revenue_krw"], d["cost_krw"], d["profit_krw"], d["break_even_customers"]),
                         (1000000, 500000, 500000, 38))
        self.assertIn("미입력", d["limitations"][-1])

    def test_zero_initial(self):
        x = sample()
        x["context"]["input"]["budget_krw"] = 0
        x["finance"]["fixed_costs"] = []
        d = simulate(x)["finance"]["data"]
        self.assertIn("0원", d["limitations"][-1])
        self.assertEqual(d["fixed_costs"], [{"name":"marketing", "amount_krw":0}])

    def test_source(self):
        x = sample()
        x["strategy"]["source_ids"] = ["S99"]
        with self.assertRaisesRegex(ValueError, "출처"):
            simulate(x)

    def test_loss(self):
        for price in (0, 2000):
            p = Pricing(price_krw=price, monthly_customers=1, basis="가정")
            d = calculate(p, Finance(**sample()["finance"]))
            self.assertLess(d["profit_krw"], 0)
            self.assertIsNone(d["break_even_customers"])

    def test_bad_cost(self):
        for n in [-1, True, 0.1]:
            with self.assertRaises(ValueError):
                Finance(**{**sample()["finance"], "variable_cost_per_customer_krw":n})
