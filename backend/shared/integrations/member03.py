"""Adapt the member-03 strategy and finance flow to the shared runner."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from backend import finance, strategy, trace
from backend.finance.loop import export_pair
from backend.strategy.feedback import review as review_finance
from backend.shared.contracts import AgentInput, AgentOutput, StageExecution, UsageRecord
from backend.shared.usage import estimate_cost_usd
from backend.strategy.feedback import start as start_finance_flow
from backend.strategy.analysis import generate


def _ctx(agent_input: AgentInput) -> dict[str, Any]:
    return {
        "project_id": agent_input.project_id,
        "input": {key: agent_input.input.get(key) for key in ("prompt", "selected_idea", "target_customer", "budget_krw")},
        "model_settings": agent_input.input.get("model_settings", {}),
        "previous_results": deepcopy(agent_input.previous_results),
        "model_id": agent_input.model_id,
        "reasoning_effort": agent_input.reasoning_effort,
    }


def _team_strategy_data(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize pre-integration strategy records that used a pricing list."""
    result = deepcopy(data)
    assumptions = result.get("pricing_assumptions", [])
    if isinstance(assumptions, list):
        if not assumptions:
            raise ValueError("전략 결과에 가격 가정이 없습니다.")
        result["pricing_assumptions"] = assumptions[0]
    return result


def _common_strategy_data(data: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(data)
    assumptions = result.get("pricing_assumptions")
    if isinstance(assumptions, list) and len(assumptions) == 1:
        result["pricing_assumptions"] = assumptions[0]
    return result


def _usage_callback():
    from backend.shared.usage.callback import CallUsage
    return CallUsage()


def _usage_records(callback, call_counts=None):
    return tuple(callback.records) if callback else ()


def caller(ctx, callbacks=None):
    def call(role, prompt, schema, payload):
        settings = ctx.get("model_settings", ctx.get("input", {}).get("model_settings", {})).get(role, {})
        role_ctx = {
            **ctx,
            "model_id": settings.get("model_id", ctx["model_id"]),
            "reasoning_effort": settings.get("reasoning_effort", ctx.get("reasoning_effort")),
            "feedback_role": role,
        }
        for callback in callbacks or []:
            callback.default_model = role_ctx["model_id"]
        return generate(role_ctx, prompt, schema, payload, callbacks)
    return call


def run_strategy(agent_input: AgentInput) -> StageExecution:
    ctx = _ctx(agent_input)
    callback = _usage_callback()
    callback.default_model = agent_input.model_id
    try:
        details = {}
        result = strategy.run(ctx, callbacks=[callback], details=details)
        details.pop("sources", None)
        trace.note(details=details)
    except Exception as error:
        from backend.shared.contracts import StageFailure
        raise StageFailure(str(error), tuple(callback.records)) from error
    data = _common_strategy_data(result["data"])
    return StageExecution(
        AgentOutput(summary=result["summary"], data=data),
        usage=_usage_records(callback, {agent_input.model_id: 1}),
    )


def _build_finance_result(
    ctx: dict[str, Any],
    *,
    demo: bool,
) -> StageExecution:
    callback = _usage_callback()
    previous_strategy = ctx["previous_results"]["strategy"]
    base = {
        "summary": previous_strategy["summary"],
        "data": _team_strategy_data(previous_strategy["data"]),
    }
    ctx["previous_results"]["strategy"] = base

    if demo:
        baseline = {"summary": "[DEMO] 비교용 기본 월 비용 가정", "data": {}}
    else:
        callback.default_model = ctx["model_id"]
        try:
            baseline = finance.run(ctx, callbacks=[callback])
            trace.note(baseline=baseline["data"])
        except Exception as error:
            from backend.shared.contracts import StageFailure
            raise StageFailure(str(error), tuple(callback.records)) from error

    strategy_setting = ctx.get("model_settings", {}).get("strategy", {})
    strategy_ctx = {
        **ctx,
        "model_id": strategy_setting.get("model_id", ctx["model_id"]),
        "reasoning_effort": strategy_setting.get("reasoning_effort"),
    }
    try:
        flow_state = start_finance_flow(
            strategy_ctx, base, baseline, demo=demo,
            call=None if demo else caller(strategy_ctx, [callback]),
        )
    except Exception as error:
        from backend.shared.contracts import StageFailure
        raise StageFailure(str(error), tuple(callback.records)) from error
    exported = export_pair(base, flow_state["review"]["final"])["finance"]
    data = exported["data"]
    finance_flow = {
        "state": flow_state,
        "options": flow_state["options"],
        "selected": flow_state["selected"],
        "review": flow_state["review"],
        "approval_required": True,
        "approval_version": 1,
        "approved_choice": None,
        "approved": None,
        "actuals": [],
    }
    return StageExecution(
        AgentOutput(
            summary="재무 대안 3개를 같은 손익 시나리오로 비교했습니다. 사용자 승인 대기 중입니다.",
            data=data,
        ),
        usage=_usage_records(callback),
        finance_flow=finance_flow,
    )


def run_finance(agent_input: AgentInput) -> StageExecution:
    return _build_finance_result(_ctx(agent_input), demo=False)


def run_demo_finance(agent_input: AgentInput) -> StageExecution:
    return _build_finance_result(_ctx(agent_input), demo=True)


def review_after_actual(
    flow: dict[str, Any],
    history: list[dict[str, Any]],
    *,
    strategy_context: dict[str, Any],
) -> tuple[dict[str, Any], tuple[UsageRecord, ...]]:
    state = deepcopy(flow["state"])
    state["approved"] = deepcopy(flow["approved"])
    usage = _usage_callback()
    call = None if state.get("demo") else caller(strategy_context, [usage])
    return review_finance(state, history, call), tuple(usage.records)
