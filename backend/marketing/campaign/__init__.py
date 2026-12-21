from ..customer import Customer, Money, Record, Text


class Channel(Record):
    name: Text
    plan: Text
    budget_krw: Money


class Campaign(Record):
    title: Text
    content: Text


class Goal(Record):
    name: Text
    target: Text
    measurement: Text


class Draft(Customer):
    channels: list[Channel]
    campaigns: list[Campaign]
    ad_copy: list[Text]
    kpis: list[Goal]
    source_ids: list[Text]
    limitations: list[Text]


class Proposal(Record):
    """마케팅 제안서. 월 합계는 모델이 아닌 Python에서 계산합니다."""
    summary: Text
    data: Draft


class Marketing(Draft):
    monthly_budget_krw: Money
