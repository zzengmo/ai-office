"""AI OFFICE 4번 마케팅. 공통 runner에서 run(ctx) 또는 run(**ctx)로 호출합니다."""
import json
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from .inputs import MODEL_ID, Request
from .campaign import Proposal
from .budget import validate_plan
from .prompts import SYSTEM


from .campaign.checks import (
    review, check_evidence, cost_notes, evidence_excerpt, execution_notes, decision_context,
)


def finalize(request, proposal):
    prev = request.previous_results
    draft = proposal.data
    total = validate_plan(prev, draft)
    if not all([draft.channels, draft.campaigns, draft.ad_copy, draft.kpis]):
        raise ValueError("채널, 캠페인, 광고 문안, 성과 목표를 확인하세요.")
    data = draft.model_dump()
    # 예산 보류는 허용하되 대표가 검토할 잔액을 정확히 표시합니다.
    data["limitations"].extend(review(draft))
    data["limitations"].extend(execution_notes(draft))
    data["limitations"].extend(check_evidence(prev, proposal))
    data["limitations"].extend(cost_notes(prev, total))
    remaining = prev.finance.data.limit - total
    if remaining:
        data["limitations"].append(f"월 홍보비 중 {remaining:,}원은 미배정입니다. 추가 집행 전 승인하세요.")
    data["monthly_budget_krw"] = total
    if not any(c.name == "marketing" for c in prev.finance.data.fixed_costs):
        data["limitations"].append("월 마케팅 항목이 없어 예산을 0원으로 제한했습니다.")
    if not draft.source_ids:
        data["limitations"].append("마케팅 제안에 연결된 조사 출처가 없어 현장 검증이 필요합니다.")
    data["source_ids"] = list(dict.fromkeys(data["source_ids"]))
    data["limitations"] = list(dict.fromkeys(data["limitations"]))
    return {"summary": proposal.summary, "data": data}


def run(ctx=None, *, model=None, config=None, **fields):
    if ctx is not None and fields:
        raise ValueError("ctx 또는 개별 필드 중 한 방식만 사용하세요.")
    req = Request.model_validate(fields if ctx is None else ctx)
    prev = req.previous_results
    # 탐색 후보와 최초 질문은 확정된 아이디어의 근거로 전송하지 않습니다.
    keywords = " ".join([req.input.selected_idea, req.input.target_customer or "",
                         *prev.strategy.data.customer_segments])
    brief = {
        "decision": decision_context(prev),
        "selected_idea": req.input.selected_idea,
        "target_customer": req.input.target_customer,
        "research": prev.research.data.model_dump(exclude={"sources"}),
        "sources": [{"source_id": s.source_id, "title": s.title,
                     "evidence": evidence_excerpt(s.evidence, keywords)} for s in prev.research.data.sources],
        "strategy": prev.strategy.data.model_dump(),
        "monthly_limit_krw": prev.finance.data.limit,
        "monthly_price_krw": prev.finance.data.price_krw,
        "variable_cost_per_customer_krw": prev.finance.data.variable_cost_per_customer_krw,
        "monthly_customers_assumption": prev.finance.data.monthly_customers,
        "finance_assumptions": prev.finance.data.assumptions,
        "finance_limitations": prev.finance.data.limitations,
    }
    # 적자 구조나 조사 근거 부족 여부에 따라 전략의 우선순위를 바꿉니다.
    f = prev.finance.data
    brief["unit_margin_krw"] = f.price_krw - f.variable_cost_per_customer_krw
    brief["evidence_available"] = any(s.evidence.strip() for s in prev.research.data.sources)
    allow_correction = model is None
    if model is None:
        load_dotenv()
        options = {"reasoning_effort": req.reasoning_effort} if req.reasoning_effort else {}
        model = ChatOpenAI(model=req.model_id, timeout=90, max_retries=0, **options)
    if getattr(model, "model_name", None) != req.model_id:
        raise ValueError("마케팅 요청 모델 ID와 실제 모델이 다릅니다.")
    # 공통 실행부가 전달한 콜백이 API 사용량을 기록합니다.
    agent = model.with_structured_output(Proposal, method="function_calling")
    proposal = None
    try:
        proposal = agent.invoke([("system", SYSTEM), ("human", json.dumps(brief, ensure_ascii=False))],
                                config=config)
        if not isinstance(proposal, Proposal):
            raise ValueError("마케팅 제안서 형식 오류")
        return finalize(req, proposal)
    except ValueError as error:
        if not allow_correction:
            raise
        correction = {"monthly_limit_krw": prev.finance.data.limit, "reason": str(error)[:240],
                      "approved_source_ids": [s.source_id for s in prev.research.data.sources]}
        messages = [("system", SYSTEM + "\n재무 한도와 출처 검토를 통과하도록 제안서를 한 번 수정하세요."),
                    ("human", json.dumps({"brief":brief, "review":correction,
                                         "previous":proposal.model_dump() if isinstance(proposal, Proposal) else None}, ensure_ascii=False))]
        revised = agent.invoke(messages, config=config)
        return finalize(req, Proposal.model_validate(revised))
