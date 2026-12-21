import json
import re
from backend.config import load_api_keys


def context(ctx):
    info = ctx["input"]
    if not isinstance(info.get("selected_idea"), str) or not info["selected_idea"].strip():
        raise ValueError("확정된 사업 주제가 필요합니다.")
    budget = info.get("budget_krw")
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("초기 자금은 0 이상의 정수 또는 null이어야 합니다.")
    research = ctx["previous_results"]["research"]["data"]
    ids = [row["source_id"] for row in research["sources"]]
    if any(not re.fullmatch(r"S[1-9][0-9]*", x) for x in ids) or len(set(ids)) != len(ids):
        raise ValueError("시장조사 출처 번호를 확인하세요.")
    return info, research, set(ids)


def check_sources(strategy, available):
    if set(strategy.source_ids) - available:
        raise ValueError("시장조사에 없는 출처가 포함됐습니다.")
    if not available and not strategy.limitations:
        raise ValueError("출처가 없으면 조사 한계를 명시해야 합니다.")


def generate(ctx, prompt, schema, payload, callbacks=None, model=None):
    load_api_keys()
    from langchain.agents import create_agent
    from langchain.agents.structured_output import ToolStrategy
    from langchain_openai import ChatOpenAI

    if model is None:
        options = {}
        if ctx.get("reasoning_effort") is not None:
            options["reasoning_effort"] = ctx["reasoning_effort"]
        model = ChatOpenAI(model=ctx["model_id"], timeout=120, max_retries=0, **options)
    agent = create_agent(model=model, system_prompt=prompt,
                         response_format=ToolStrategy(schema, handle_errors=True))
    result = agent.invoke(
        {"messages": [{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]},
        config={"callbacks": callbacks, "recursion_limit": 6,
                "metadata": {"project_id": ctx["project_id"], "role": ctx.get("feedback_role", "strategy" if schema.__name__ == "Plan" else schema.__name__.lower())}},
    )
    return result["structured_response"]
