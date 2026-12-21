"""Member 4 contract adapter for approved strategy and finance."""
from copy import deepcopy

from backend import marketing, report
from backend.shared.topics import profile
from backend.marketing.campaign import Proposal
from backend.marketing.inputs import Request
from backend.shared.contracts import AgentInput, AgentOutput, StageExecution
from backend.shared.integrations.member03 import _usage_callback, _usage_records, _team_strategy_data


def context(agent_input: AgentInput, *, reporting=False):
    previous = deepcopy(agent_input.previous_results)
    finance_data = previous["finance"]["data"]
    flow = finance_data.pop("flow", None)
    if flow and (flow.get("approval_required") or not flow.get("approved")):
        raise ValueError("재무안 승인 후 진행할 수 있습니다.")
    previous["strategy"]["data"] = _team_strategy_data(previous["strategy"]["data"])
    # The member 4 request intentionally allows only the four original project fields.
    return {
        "project_id": agent_input.project_id,
        "input": {key: agent_input.input.get(key) for key in (
            "prompt", "selected_idea", "target_customer", "budget_krw"
        )},
        "previous_results": previous,
        "model_id": None if reporting else agent_input.model_id,
        "reasoning_effort": None if reporting else agent_input.reasoning_effort,
    }


def run_marketing(agent_input: AgentInput) -> StageExecution:
    callback = _usage_callback()
    callback.default_model = agent_input.model_id
    try:
        result = marketing.run(context(agent_input), config={"callbacks": [callback]})
        from backend.marketing.performance import investigate
        investigate(agent_input,result["data"])
    except Exception as error:
        from backend.shared.contracts import StageFailure
        raise StageFailure(str(error), tuple(callback.records)) from error
    return StageExecution(AgentOutput.model_validate(result), usage=_usage_records(callback, {agent_input.model_id: 1}))


def run_demo_marketing(agent_input: AgentInput) -> StageExecution:
    ctx = context(agent_input)
    request = Request.model_validate(ctx)
    customer = ctx["input"]["target_customer"] or "초기 고객"
    topic = ctx["input"]["selected_idea"]
    sample = profile(topic)
    proposal = Proposal.model_validate({
        "summary": "[DEMO] 승인 재무안 기반 고객 검증 캠페인",
        "data": {
            "persona": customer,
            "brand_message": f"{topic} · {sample.features[0]}부터 직접 체험해 보세요.",
            "channels": [{"name": sample.channel, "plan": f"{customer} 대상 체험 모집", "budget_krw": 0}],
            "campaigns": [{"title": topic[:42]+" 첫 주 체험", "content": sample.features[-1]+" 체험 후 의견 수집"}],
            "ad_copy": [f"{topic[:38]}, 지금 시작하세요.", f"{sample.features[-1]}에 도전하세요."],
            "kpis": [{"name": sample.metric, "target": "첫 주 20%", "measurement": "매주 체험 시작자 대비 목표 달성자 비율"}],
            "source_ids": [],
            "limitations": ["DEMO: 가상 캠페인이며 실제 성과는 검증되지 않았습니다."],
        },
    })
    return StageExecution(AgentOutput.model_validate(marketing.finalize(request, proposal)))


def run_report(agent_input: AgentInput) -> StageExecution:
    return StageExecution(AgentOutput.model_validate(report.run(context(agent_input, reporting=True))))
