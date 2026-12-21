"""Stable request/result contracts shared by the four backend owners."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

TaskKey = Literal["discover", "research", "strategy", "finance", "marketing", "report"]
Role = Literal["research", "strategy", "finance", "marketing"]
TaskStatus = Literal["queued", "running", "completed", "failed", "skipped"]
ProjectStatus = Literal[
    "discovering",
    "awaiting_confirmation",
    "awaiting_finance_approval",
    "queued",
    "running",
    "completed",
    "failed",
]
EventType = Literal[
    "task_started",
    "result_saved",
    "handoff",
    "task_failed",
    "project_completed",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelSetting(StrictModel):
    model_id: str = Field(min_length=1, max_length=120)
    reasoning_effort: Optional[str] = Field(default=None, max_length=40)


class EvidenceSource(StrictModel):
    source_id: str = Field(min_length=1)
    title: str
    url: str
    evidence: str
    retrieved_at: str


class IdeaCandidate(StrictModel):
    candidate_id: str
    title: str
    problem: str
    target_customer: str
    reason: str
    source_ids: list[str] = Field(default_factory=list)


class DiscoveryData(StrictModel):
    candidates: list[IdeaCandidate] = Field(min_length=1, max_length=3)
    sources: list[EvidenceSource] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class MarketFinding(StrictModel):
    claim: str
    source_ids: list[str] = Field(default_factory=list)


class CompetitorFinding(StrictModel):
    name: str
    strength: str
    gap: str
    source_ids: list[str] = Field(default_factory=list)


class ResearchData(StrictModel):
    business_name: str
    problem: str
    solution: str
    target_segments: list[str] = Field(default_factory=list)
    market_findings: list[MarketFinding] = Field(default_factory=list)
    competitors: list[CompetitorFinding] = Field(default_factory=list)
    sources: list[EvidenceSource] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class SWOT(StrictModel):
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    opportunities: list[str] = Field(default_factory=list)
    threats: list[str] = Field(default_factory=list)


class PricingAssumption(StrictModel):
    price_krw: int = Field(ge=0)
    monthly_customers: int = Field(ge=0)
    basis: str


class Risk(StrictModel):
    risk: str
    mitigation: str
    source_ids: list[str] = Field(default_factory=list)


class StrategyData(StrictModel):
    value_proposition: str
    customer_segments: list[str] = Field(default_factory=list)
    revenue_model: str
    swot: SWOT
    mvp_features: list[str] = Field(default_factory=list)
    pricing_assumptions: PricingAssumption

    @field_validator("pricing_assumptions", mode="before")
    @classmethod
    def legacy_price_list(cls, value):
        if isinstance(value, list) and len(value) == 1:
            return value[0]
        return value
    risks: list[Risk] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class FixedCost(StrictModel):
    name: str
    amount_krw: int = Field(ge=0)


class FinanceFlow(StrictModel):
    """Stored review state for the three-option finance approval loop."""

    state: dict[str, Any]
    options: list[dict[str, Any]] = Field(min_length=3, max_length=3)
    selected: dict[str, Any]
    review: dict[str, Any]
    approval_required: bool = True
    approval_version: int = Field(default=1, ge=1)
    approved_choice: Literal["before", "final", "keep"] | None = None
    approved: dict[str, Any] | None = None
    actuals: list[dict[str, Any]] = Field(default_factory=list)


class FinanceData(StrictModel):
    period: Literal["monthly"] = "monthly"
    currency: Literal["KRW"] = "KRW"
    price_krw: int = Field(ge=0)
    monthly_customers: int = Field(ge=0)
    fixed_costs: list[FixedCost] = Field(default_factory=list)
    variable_cost_per_customer_krw: int = Field(ge=0)
    revenue_krw: int
    cost_krw: int = Field(ge=0)
    profit_krw: int
    break_even_customers: Optional[int] = Field(default=None, ge=0)
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class MarketingChannel(StrictModel):
    name: str
    plan: str
    budget_krw: int = Field(ge=0)


class Campaign(StrictModel):
    title: str
    content: str


class KPI(StrictModel):
    name: str
    target: str
    measurement: str


class MarketingData(StrictModel):
    persona: str
    brand_message: str
    channels: list[MarketingChannel] = Field(default_factory=list)
    monthly_budget_krw: int = Field(ge=0)
    campaigns: list[Campaign] = Field(default_factory=list)
    ad_copy: list[str] = Field(default_factory=list)
    kpis: list[KPI] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ReportSection(StrictModel):
    heading: str
    body: str


class ReportData(StrictModel):
    title: str
    sections: list[ReportSection] = Field(default_factory=list)
    markdown: str
    source_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AgentOutput(StrictModel):
    summary: str = Field(min_length=1)
    data: dict[str, Any]


RESULT_MODELS: dict[str, type[BaseModel]] = {
    "discover": DiscoveryData,
    "research": ResearchData,
    "strategy": StrategyData,
    "finance": FinanceData,
    "marketing": MarketingData,
    "report": ReportData,
}


def validate_agent_output(task_key: str, value: AgentOutput | dict[str, Any]) -> AgentOutput:
    """Validate the common envelope and the exact role-specific JSON object."""
    if task_key not in RESULT_MODELS:
        raise ValueError(f"Unknown task_key: {task_key}")
    envelope = AgentOutput.model_validate(value)
    parsed_data = RESULT_MODELS[task_key].model_validate(envelope.data)
    envelope.data = parsed_data.model_dump(mode="json")
    if task_key in ("discover", "research"):
        sources = envelope.data.get("sources", [])
        source_ids = [source["source_id"] for source in sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError(f"{task_key} returned duplicate source_id values")
        if task_key == "discover":
            candidate_ids = [
                candidate["candidate_id"]
                for candidate in envelope.data["candidates"]
            ]
            if len(candidate_ids) != len(set(candidate_ids)):
                raise ValueError("discover returned duplicate candidate_id values")
        known = set(source_ids)
        referenced: set[str] = set()
        if task_key == "discover":
            for candidate in envelope.data["candidates"]:
                referenced.update(candidate["source_ids"])
        else:
            for finding in envelope.data["market_findings"]:
                referenced.update(finding["source_ids"])
            for competitor in envelope.data["competitors"]:
                referenced.update(competitor["source_ids"])
        missing = referenced - known
        if missing:
            raise ValueError(
                f"{task_key} referenced missing source IDs: {', '.join(sorted(missing))}"
            )
    if task_key == "finance":
        data = envelope.data
        customers = data["monthly_customers"]
        fixed = sum(item["amount_krw"] for item in data["fixed_costs"])
        variable = data["variable_cost_per_customer_krw"]
        price = data["price_krw"]
        margin = price - variable
        expected = {
            "revenue_krw": price * customers,
            "cost_krw": fixed + variable * customers,
            "profit_krw": margin * customers - fixed,
            "break_even_customers": (fixed + margin - 1) // margin if margin > 0 else None,
        }
        for key, value in expected.items():
            if data[key] != value:
                raise ValueError(f"재무 검산 불일치: {key}")
    elif task_key == "marketing":
        data = envelope.data
        if data["monthly_budget_krw"] != sum(c["budget_krw"] for c in data["channels"]):
            raise ValueError("마케팅 채널 예산 합계 불일치")
    return envelope


@dataclass(frozen=True)
class AgentInput:
    project_id: str
    task_key: str
    input: dict[str, Any]
    previous_results: dict[str, dict[str, Any]]
    model_id: str | None
    reasoning_effort: Optional[str] = None


@dataclass(frozen=True)
class UsageRecord:
    model_id: str
    status: Literal["completed", "failed"]
    call_count: int = 1
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None


@dataclass(frozen=True)
class StageExecution:
    output: AgentOutput | dict[str, Any]
    usage: tuple[UsageRecord, ...] = field(default_factory=tuple)
    finance_flow: dict[str, Any] | None = None


class StageFailure(RuntimeError):
    """A stage failure that can carry a failed model-call record."""

    def __init__(self, message: str, usage: tuple[UsageRecord, ...] = ()) -> None:
        super().__init__(message)
        self.usage = usage

