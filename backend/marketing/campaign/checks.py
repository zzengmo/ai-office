"""마케팅 결과의 근거와 실행 가능성을 모델 재호출 없이 점검합니다."""
import re
from decimal import Decimal


def review(draft):
    notes = []
    variants = {re.sub(r"[\W_]+", "", text.casefold()) for text in draft.ad_copy[:2]}
    if len(variants) < 2:
        notes.append("문안 비교 전 고객의 문제와 기대 효과를 다룬 서로 다른 시안 두 개를 준비하세요.")
    for goal in draft.kpis:
        criteria = goal.target + " " + goal.measurement
        if not re.search(r"\d", re.sub(r"\d+\s*(?:개월|주차|주|일|월|년)", "", goal.target)):
            notes.append(f"{goal.name} 목표에 측정 가능한 수치를 추가하세요.")
        if not re.search(r"하루|매일|일간|매주|주간|주차|월간|매월|월별|월 |분기|개월|연간|\d+\s*[일주월년]", criteria):
            notes.append(f"{goal.name} 목표의 집계 기간을 확인하세요.")
        if "%" in goal.target and not any(x in criteria for x in ("대비", "분모", " 중 ", "/", "÷", "나눈")):
            notes.append(f"{goal.name} 측정 시 분모와 분자를 명시하세요.")
        if re.search("전환율|클릭률|신청률|참여율|완료율", goal.name):
            # 상대 증가율은 100%를 넘을 수 있으므로 절대 비율만 점검합니다.
            if not re.search("증가|향상|상승|개선|성장|대비", goal.name + goal.target):
                for n in re.findall(r"(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*%", goal.target.replace(",", "")):
                    if not 0 <= Decimal(n) <= 100:
                        notes.append(f"{goal.name}의 절대 비율 목표는 0~100% 범위로 재검토하세요.")
                        break
    return notes


def evidence_excerpt(text, keywords, limit=400):
    """긴 근거는 고객·제품 관련 문장과 마지막 단서를 우선해 원문 순으로 발췌합니다."""
    if len(text) <= limit:
        return text
    words = set(re.findall(r"[가-힣A-Za-z0-9]{2,}", keywords.casefold()))
    chunks = [text[i:min(i+120, len(text)-120)] for i in range(120, len(text)-120, 120)]
    def score(i):
        return sum(word in chunks[i].casefold() for word in words)
    best = max(range(len(chunks)), key=score)
    return " … ".join([text[:120], chunks[best], text[-120:]])


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, (list, dict)):
        for item in (obj.values() if isinstance(obj, dict) else obj):
            yield from _strings(item)


def check_evidence(prev, proposal):
    """정식 조사 ID와 모든 생성 문구를 대조합니다. 사실 여부 자체는 검증하지 않습니다."""
    data = proposal.data
    refs = set(data.source_ids)
    for text in _strings(proposal.model_dump()):
        for tag in re.findall(r"\[\s*([SD]\d+(?:\s*[,;/]\s*[SD]\d+)*)\s*\]", text, re.I):
            if not set(re.findall(r"[SD]\d+", tag.upper())) <= refs:
                raise ValueError("본문 인용과 마케팅 source_ids가 일치하지 않습니다.")
    notes = []
    for source in prev.research.data.sources:
        if source.source_id in refs and not source.evidence.strip():
            notes.append(f"{source.source_id}의 근거 본문을 확인한 뒤 게시하세요.")
    for i, copy in enumerate(data.ad_copy, 1):
        if re.search(r"https?://|www\.|\[\s*[SD]\d+", copy, re.I):
            notes.append(f"시안 {i}의 링크 또는 내부 인용을 제거하고 승인된 방문 주소를 사용하세요.")
        if re.search(r"(?:무조건|반드시|100\s*%).{0,12}(?:성공|합격|효과|보장)|(?:국내|업계)\s*(?:최초|유일|1위)", copy):
            notes.append(f"시안 {i}의 보장·비교 표현은 근거를 확인하고 게시 전에 수정하세요.")
    return notes


def cost_notes(prev, spend):
    """당월 광고비만 회수하는 조건입니다. 전체 사업 손익분기와 구분합니다."""
    f = prev.finance.data
    pricing = prev.strategy.data.pricing_assumptions
    notes = []
    if (pricing.price_krw, pricing.monthly_customers) != (f.price_krw, f.monthly_customers):
        notes.append("전략과 재무의 가격 또는 고객 수 가정이 다릅니다. 재무 기준을 사용했으며 게시 전 확정이 필요합니다.")
    if spend:
        margin = f.price_krw - f.variable_cost_per_customer_krw
        if margin <= 0:
            notes.append("고객당 당월 공헌이익이 0원 이하입니다. 유료 광고 집행 전 가격과 변동비를 재검토하세요.")
        else:
            customers = (spend + margin - 1) // margin
            notes.append(f"당월 고객당 공헌이익 {margin:,}원 가정에서 배정액 {spend:,}원만 회수하려면 "
                         f"광고로 추가된 유료 고객이 최소 {customers:,}명 필요합니다. 다른 고정비는 제외한 조건입니다.")
            if customers > f.monthly_customers:
                notes.append("광고비 회수 필요 인원이 재무팀의 월 전체 고객 가정보다 많습니다. 집행 규모를 줄여 검토하세요.")
    return notes


def execution_notes(plan):
    """집행 전에 확인할 운영상 누락만 표시하며 예산을 재배정하지 않습니다."""
    notes = []
    for channel in plan.channels:
        if channel.budget_krw and not re.search(
                "중단|중지|보류|멈추|줄이|축소|철회|재검토|종료", channel.plan):
            notes.append(f"{channel.name} 유료 집행 전 중단 조건을 정하세요.")
    if len(plan.channels) > 1:
        plans = {"".join(c.plan.lower().split()) for c in plan.channels}
        if len(plans) < len(plan.channels):
            notes.append("동일한 채널 계획이 반복됩니다. 채널별 유입 경로와 역할을 구분하세요.")
    titles = {"".join(c.title.lower().split()) for c in plan.campaigns}
    if len(titles) != len(plan.campaigns):
        notes.append("동일한 캠페인 제목이 있습니다. 회차와 실행 목적을 구분하세요.")
    return notes


def decision_context(prev):
    """재무 조건과 조사 범위에 따라 우선 검증할 문제를 선택합니다."""
    f = prev.finance.data
    r = prev.research.data
    evidence = {s.source_id for s in r.sources if s.evidence.strip()}
    verified = [v for v in r.market_findings if evidence.intersection(v.source_ids)]
    competitors = [v for v in r.competitors if evidence.intersection(v.source_ids)]
    if not f.limit:
        focus = "유료 광고 없이 직접 고객 반응을 확인하고 시간과 문의 건수를 추적하세요."
    elif f.price_krw <= f.variable_cost_per_customer_krw:
        focus = "당월 고객당 공헌이익이 양수가 아닙니다. 유료 고객 확대 전에 가격 수용성부터 확인하세요."
    elif not verified:
        focus = "시장 근거가 부족합니다. 고객 인터뷰나 사전 신청으로 수요부터 확인하고 유료 실험의 승인 조건을 정하세요."
    else:
        focus = "조사 근거와 연결된 고객 한 집단부터 검증하고, 예산 확대와 중단 조건을 비교하세요."
    return {
        "focus": focus,
        "findings_with_evidence": len(verified),
        "competitors_with_evidence": len(competitors),
        "evidence_ids": sorted(evidence),
    }
