def make(prev):
    r,s,f,m = [x.data for x in (prev.research,prev.strategy,prev.finance,prev.marketing)]
    limits = [f"{name} · {v}" for name,x in zip(["조사","전략","재무","마케팅"],[r,s,f,m]) for v in x.limitations]
    def group(title, values):
        return title + "\n" + ("\n".join("- "+v for v in values) or "- 자료 없음")
    def refs(x):
        return "[" + (", ".join(x.source_ids) or "근거 미확인") + "]"
    p=s.pricing_assumptions
    blocks={
        "사업 개요":[r.business_name, r.problem, r.solution, group("고객",r.target_segments)],
        "시장·경쟁 분석":[group("시장 근거",[f"{x.claim} {refs(x)}" for x in r.market_findings]),
            group("경쟁사 · 강점 / 빈틈",[f"{x.name} · {x.strength} / {x.gap} {refs(x)}" for x in r.competitors])],
        "사업 전략":[s.value_proposition, s.revenue_model, refs(s), group("고객군",s.customer_segments),
            group("핵심 기능",s.mvp_features),f"가격 가정 {p.price_krw}원 × 월 {p.monthly_customers}명 · {p.basis}",
            *[group(k,v) for k,v in zip(["강점","약점","기회","위협"],s.swot.model_dump().values())]],
        "재무":[f"월 추정 · 단가 {f.price_krw}원 / 고객 {f.monthly_customers}명 / 고객당 변동비 {f.variable_cost_per_customer_krw}원",
            group("월 고정비",[f"{x.name} {x.amount_krw}원" for x in f.fixed_costs]),
            f"매출 {f.revenue_krw}원 · 비용 {f.cost_krw}원 · 영업손익 {f.profit_krw}원",
            "손익분기 고객 수 "+("산정 불가" if f.break_even_customers is None else str(f.break_even_customers)+"명"),group("재무 가정",f.assumptions)],
        "마케팅":[prev.marketing.summary,m.persona,m.brand_message,refs(m),
            group(f"월 배정 {m.monthly_budget_krw}원 / 한도 {f.limit}원",[f"{x.name} {x.budget_krw}원 · {x.plan}" for x in m.channels]),
            group("캠페인",[x.title+" · "+x.content for x in m.campaigns]),group("광고 문안",m.ad_copy),
            group("KPI 목표 (실적 아님)",[f"{x.name} · {x.target} · {x.measurement}" for x in m.kpis])],
        "위험 및 한계":[group("위험과 대응",[x.risk+" "+refs(x)+" → "+x.mitigation for x in s.risks]),group("검증 한계",limits)],
        "출처":[group("정식 조사 자료",[f"[{x.source_id}] {x.title} · {x.retrieved_at}\n  {x.url}\n  {x.evidence}" for x in r.sources])]
    }
    return [{"heading":k,"body":"\n\n".join(v)} for k,v in blocks.items()],limits
