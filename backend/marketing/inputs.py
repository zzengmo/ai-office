"""최종 기획서 20~22쪽. 공통 runner가 넘긴 완료 결과만 검증합니다."""
from typing import Generic, Literal, TypeVar
from uuid import UUID
from pydantic import Field, model_validator, field_validator
from .customer import Record, Text, Money
from .campaign import Marketing

MODEL_ID = "gpt-6-luna"
T = TypeVar("T")


class Result(Record, Generic[T]):
    summary: str
    data: T


class Project(Record):
    prompt: str
    selected_idea: Text
    target_customer: str | None
    budget_krw: Money | None


class Source(Record):
    source_id: str
    title: str
    url: str
    evidence: str
    retrieved_at: str


class Finding(Record):
    claim: str
    source_ids: list[str]


class Competitor(Record):
    name: str
    strength: str
    gap: str
    source_ids: list[str]


class Research(Record):
    business_name: str
    problem: str
    solution: str
    target_segments: list[str]
    market_findings: list[Finding]
    competitors: list[Competitor]
    sources: list[Source]
    limitations: list[str]


class Swot(Record):
    strengths: list[str]
    weaknesses: list[str]
    opportunities: list[str]
    threats: list[str]


class Pricing(Record):
    price_krw: Money
    monthly_customers: Money
    basis: str


class Risk(Record):
    risk: str
    mitigation: str
    source_ids: list[str] = Field(default_factory=list)


class Strategy(Record):
    value_proposition: str
    customer_segments: list[str]
    revenue_model: str
    swot: Swot
    mvp_features: list[str]
    pricing_assumptions: Pricing
    risks: list[Risk]
    source_ids: list[str]
    limitations: list[str]


class Cost(Record):
    name: str
    amount_krw: Money


class Finance(Record):
    period: Literal["monthly"]
    currency: Literal["KRW"]
    price_krw: Money
    monthly_customers: Money
    fixed_costs: list[Cost]
    variable_cost_per_customer_krw: Money
    revenue_krw: Money
    cost_krw: Money
    profit_krw: int
    break_even_customers: Money | None
    assumptions: list[str]
    limitations: list[str]

    @model_validator(mode="after")
    def check_finance(self):
        # 10-G절 검산만 수행합니다. 재무팀의 결과를 임의로 고치지 않습니다.
        fixed = sum(c.amount_krw for c in self.fixed_costs)
        revenue = self.price_krw * self.monthly_customers
        cost = fixed + self.variable_cost_per_customer_krw * self.monthly_customers
        margin = self.price_krw - self.variable_cost_per_customer_krw
        expected = {
            "revenue_krw": revenue,
            "cost_krw": cost,
            "profit_krw": revenue - cost,
            "break_even_customers": (fixed + margin - 1) // margin if margin > 0 else None,
        }
        errors = [key for key, value in expected.items() if getattr(self, key) != value]
        if errors:
            raise ValueError("재무 계산 불일치 · " + ", ".join(errors))
        return self

    @property
    def limit(self):
        # 초기 자본과 월 홍보비는 다릅니다. 항목이 없으면 무료 채널만 허용합니다.
        return sum(c.amount_krw for c in self.fixed_costs if c.name == "marketing")


class Previous(Record):
    discover: Result[dict] | None = None
    research: Result[Research]
    strategy: Result[Strategy]
    finance: Result[Finance]


class ForReport(Previous):
    marketing: Result[Marketing]


class Request(Record):
    project_id: str
    input: Project
    previous_results: Previous
    model_id: Literal["gpt-6-luna", "gpt-6.2-sol", "gpt-6.3-astra", "gpt-5.4-mini-2026-03-17"]
    reasoning_effort: str | None

    @field_validator("project_id")
    @classmethod
    def valid_uuid(cls, value):
        UUID(value)
        return value

    @model_validator(mode="after")
    def check_sources(self):
        import re
        from urllib.parse import urlsplit
        prev = self.previous_results
        research = prev.research.data
        ids = set()
        for index, source in enumerate(research.sources):
            location = f"previous_results.research.data.sources.{index}"
            try:
                url = urlsplit(source.url)
                _ = url.port
            except ValueError:
                raise ValueError(location + ".url 형식 오류") from None
            if (url.scheme not in ("https", "http") or not url.hostname
                    or url.username is not None or any(c.isspace() for c in source.url)):
                raise ValueError(location + ".url 확인 필요")
            if not re.fullmatch(r"S[1-9][0-9]*", source.source_id) or source.source_id in ids:
                raise ValueError(location + ".source_id 중복 또는 형식 오류")
            ids.add(source.source_id)
        strategy = prev.strategy.data
        additional = {match[1] for note in strategy.limitations
                      if (match := re.match(r"전략 검색 참고 \[(T[1-9]\d*)\] https?://\S+$", note))}
        for risk in strategy.risks:
            if set(risk.source_ids) - ids - additional:
                raise ValueError("위험 출처가 조사 또는 전략 자료에 없습니다.")
        for item in [*research.market_findings, *research.competitors, prev.strategy.data]:
            if not set(item.source_ids) <= ids:
                raise ValueError("정식 조사 자료에 없는 출처입니다.")
        return self


class ReportRequest(Request):
    previous_results: ForReport
    model_id: None
    reasoning_effort: None
