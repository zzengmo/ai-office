"""Deterministic, clearly labelled sample handlers for the team demo."""

from __future__ import annotations

from backend.shared.contracts import AgentInput, AgentOutput, StageExecution
from backend.shared.integrations.member03 import run_demo_finance
from backend.shared.integrations.member04 import run_demo_marketing, run_report
from backend.shared.workflow.runner import StageHandler

from backend.shared.topics import profile


def demo_discover(item: AgentInput) -> StageExecution:
    topic = item.input["prompt"].strip()[:260]
    sample = profile(topic)
    directions = [
        (topic, "첫 체험", f"{sample.features[0]}부터 작게 검증합니다."),
        (topic+" · 재방문 실험", "재방문", f"{sample.metric}을 비교합니다."),
        (topic+" · 커뮤니티 공개", "초기 유입", f"{sample.channel}에서 첫 이용자를 모집합니다."),
    ]
    candidates = [
        dict(candidate_id=f"candidate-{i:02}", title=title, target_customer=sample.audience,
             problem=sample.problem, reason=f"{goal} · {action}", source_ids=[])
        for i,(title,goal,action) in enumerate(directions,1)
    ]
    return StageExecution(AgentOutput(
        summary=f"[DEMO] {topic} · 시작 방향 3가지",
        data=dict(candidates=candidates, sources=[], limitations=["입력에 맞춘 예시입니다. 실시간 조사와 AI 호출은 LIVE에서 진행합니다."]),
    ))


def demo_research(item: AgentInput) -> StageExecution:
    topic = item.input["selected_idea"]
    sample = profile(topic)
    audience = item.input.get("target_customer") or sample.audience
    return StageExecution(AgentOutput(
        summary=f"[DEMO] {topic} · {audience} 대상 체험 가설",
        data=dict(business_name=topic, target_segments=[audience], problem=sample.problem,
                  solution=f"{topic}에서 " + " → ".join(sample.features),
                  market_findings=[dict(claim=f"검증 가설 · {audience}에게 {sample.features[0]} 경험을 제공하고 {sample.metric}을 측정한다.", source_ids=[])],
                  competitors=[], sources=[], limitations=["DEMO · 시장 규모, 경쟁 서비스, 고객 수요는 실조사 전입니다."]),
    ))


def _demo_strategy(item: AgentInput) -> StageExecution:
    research = item.previous_results["research"]["data"]
    topic = item.input["selected_idea"]
    sample = profile(topic)
    return StageExecution(AgentOutput(
        summary=f"[DEMO] {topic} · {sample.metric} 검증",
        data=dict(value_proposition=research["solution"], customer_segments=research["target_segments"],
                  revenue_model=f"{topic} 체험 후 추가 기능의 구매 의사를 확인한다.",
                  swot=dict(strengths=[sample.features[0]], weaknesses=["유료 전환 가설 검증 전"],
                            opportunities=[sample.channel+" 시범 공개"], threats=["기존 무료 대체재"]),
                  mvp_features=list(sample.features),
                  pricing_assumptions=dict(price_krw=0, monthly_customers=0, basis="DEMO · 재무 대안 선택 전"),
                  risks=[dict(risk=f"{sample.features[0]} 단계에서 이탈할 수 있음",
                              mitigation=f"{sample.metric}과 이탈 사유를 기록한다.")],
                  source_ids=[], limitations=["DEMO · 사업성 및 가격 가설입니다."]),
    ))


def build_demo_handlers() -> dict[str, StageHandler]:
    return {
        "discover": demo_discover,
        "research": demo_research,
        "strategy": _demo_strategy,
        "finance": run_demo_finance,
        "marketing": run_demo_marketing,
        "report": run_report,
    }


def build_unimplemented_handler(task_key: str) -> StageHandler:
    def fail(_: AgentInput) -> StageExecution:
        raise RuntimeError(
            f"{task_key} 실제 Agent가 아직 연결되지 않았습니다. "
            "팀 담당 모듈을 WorkflowRunner handlers에 등록하세요."
        )

    return fail

