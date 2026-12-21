import re
from ..strategy.analysis import context, generate, check_sources
from .cost_search import lookup, tavily
from ..strategy.business import Strategy
from .assumptions import Finance, FixedCost
from .calculation import calculate
from .prompts import SYSTEM
from .validation import verify


def run(ctx, *, callbacks=None, model=None, search=tavily, search_mode="auto"):
    info, research, ids = context(ctx)
    strategy = Strategy.model_validate(ctx["previous_results"]["strategy"]["data"])
    check_sources(strategy, ids)
    refs, notes = ([],[]) if search_mode=="grounded" else lookup(info, search, search_mode)
    payload = {"input": info, "research": research, "strategy": strategy.model_dump(),
               "finance_search": refs, "search_limitations": notes}
    costs = Finance.model_validate(generate(ctx, SYSTEM, Finance, payload, callbacks, model)).model_copy(deep=True)
    links = {item["id"]:item["url"] for item in refs}
    links.update({s["source_id"]:s["url"] for s in research["sources"]})
    cited = set()
    for line in costs.assumptions + costs.limitations:
        if re.search(r"https?://", line, re.I):
            raise ValueError("재무 모델은 URL 대신 출처 번호를 사용해야 합니다.")
        cited.update(re.findall(r"(?<![A-Za-z0-9])([FS][0-9]+)(?![A-Za-z0-9])", line))
    if cited - links.keys():
        raise ValueError("재무 분석에 확인되지 않은 출처 번호가 있습니다.")
    costs.limitations.extend(notes)
    if not cited:
        costs.limitations.append("인용된 비용 근거가 없어 모든 비용을 추정치로 표시합니다.")
    if refs and not cited.intersection(r["id"] for r in refs):
        costs.limitations.append("재무 검색 자료는 비용 근거로 인용되지 않았습니다.")
    for code in sorted(cited):
        costs.assumptions.append(f"[{code}] {links[code]}")
    if not any(c.name == "marketing" for c in costs.fixed_costs):
        costs.fixed_costs.append(FixedCost(name="marketing", amount_krw=0))
        costs.limitations.append("마케팅 비용 제안이 없어 월 광고비 상한을 0원으로 설정했습니다.")
    p = strategy.pricing_assumptions
    costs.assumptions.insert(0, p.basis)
    budget = info.get("budget_krw")
    label = "미입력" if budget is None else f"{budget:,}원"
    costs.limitations.append(f"초기 자금 {label}. 일회성 창업비는 월 손익에서 제외해 자금 충족 여부는 미확정입니다.")
    data = dict(period="monthly", currency="KRW", price_krw=p.price_krw,
                monthly_customers=p.monthly_customers, **costs.model_dump(), **calculate(p, costs))
    verify(data)
    if search_mode=="grounded":
        from ..evidence import label_finance
        label_finance(data,research["market_findings"],research["sources"])
    k = data["break_even_customers"]
    point = f"{k:,}명" if k is not None else "산정 불가(가격이 고객당 변동비 이하)"
    summary = (f"월 예상 매출 {data['revenue_krw']:,}원 · 비용 {data['cost_krw']:,}원 · "
               f"손익 {data['profit_krw']:,}원 · 손익분기 고객 수 {point}")
    return {"summary": summary, "data": data}
