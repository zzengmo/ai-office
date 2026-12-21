from .analysis import context, generate, check_sources
from .details import Plan, evaluate, deliver
from .prompts import SYSTEM
from .search import collect, tavily


def run(ctx, *, callbacks=None, model=None, search=tavily, search_mode="auto", details=None):
    info, research, ids = context(ctx)
    topic = " ".join(info["selected_idea"].split())[:90]
    names = " ".join(c["name"] for c in research.get("competitors", [])[:2])[:45]
    queries = [f"{topic} {names} 경쟁 서비스 공식 가격 기능 비교",
               f"{topic} 고객 수요 이용자 불만 시장 성장 진입 장벽 조사 사례"]
    refs, notes = ([],[]) if search_mode=="grounded" else collect(zip(("경쟁사", "수요와 위험"), queries), search, search_mode, "T", "전략")
    sources = {x["source_id"]: x for x in research["sources"] if x.get("url") and x.get("evidence")}
    sources.update({r["id"]:r for r in refs})
    payload = dict(input=info, research=research, additional_sources=refs, search_notes=notes)
    plan = Plan.model_validate(generate(ctx, SYSTEM, Plan, payload, callbacks, model)).model_copy(deep=True)
    check_sources(plan, ids)
    total = evaluate(plan, sources)
    result, extra = deliver(plan, total, sources, notes, queries if search_mode != "off" else [])
    if details is not None:
        details.update(extra)
    return result
