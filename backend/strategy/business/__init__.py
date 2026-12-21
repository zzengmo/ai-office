from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Count = Annotated[int, Field(ge=0)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Pricing(Record):
    price_krw: Count
    monthly_customers: Count
    basis: Text


class Risk(Record):
    risk: Text
    mitigation: Text
    source_ids: list[Text] = Field(default_factory=list)


class SWOT(Record):
    strengths: list[Text]
    weaknesses: list[Text]
    opportunities: list[Text]
    threats: list[Text]


class Strategy(Record):
    value_proposition: Text
    customer_segments: list[Text]
    revenue_model: Text
    swot: SWOT
    mvp_features: list[Text]
    pricing_assumptions: Pricing
    risks: list[Risk]
    source_ids: list[Text]
    limitations: list[Text]
