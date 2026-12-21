def validate_plan(prev, plan):
    """광고 집행 전 제안 금액과 출처를 확인하고 원 단위 합계를 반환합니다."""
    names = ["".join(c.name.casefold().split()) for c in plan.channels]
    if len(set(names)) != len(names):
        raise ValueError("같은 채널에 예산을 중복 배정했습니다.")
    limit = prev.finance.data.limit
    total = sum(c.budget_krw for c in plan.channels)
    if total > limit:
        raise ValueError(f"월 마케팅 예산 초과 ({total:,}원 / {limit:,}원)")
    ids = {s.source_id for s in prev.research.data.sources}
    if not set(plan.source_ids) <= ids:
        raise ValueError("마케팅 출처는 정식 시장조사 결과만 사용할 수 있습니다.")
    return total
