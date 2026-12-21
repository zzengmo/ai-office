from ...strategy.business import Count, Record, Text


class FixedCost(Record):
    name: Text
    amount_krw: Count


class Finance(Record):
    fixed_costs: list[FixedCost]
    variable_cost_per_customer_krw: Count
    assumptions: list[Text]
    limitations: list[Text]
