# 서버 실행 기준이 프로젝트 루트인 경우와 backend인 경우를 모두 지원합니다.
if __package__ == "report":
    from marketing.inputs import ReportRequest
    from marketing.budget import validate_plan
    from marketing.campaign.checks import check_evidence
else:
    from ..marketing.inputs import ReportRequest
    from ..marketing.budget import validate_plan
    from ..marketing.campaign.checks import check_evidence
from .sections import make
from .output import markdown


def run(ctx=None, **fields):
    if ctx is not None and fields:
        raise ValueError("입력 중복")
    prev = ReportRequest.model_validate(fields if ctx is None else ctx).previous_results
    m = prev.marketing.data
    if validate_plan(prev,m) != m.monthly_budget_krw:
        raise ValueError("마케팅 예산 합계 불일치")
    check_evidence(prev, prev.marketing)
    sections, limits = make(prev)
    title = prev.research.data.business_name + " 사업계획서"
    return dict(summary=prev.research.summary,data=dict(title=title, sections=sections,
        markdown=markdown(title,sections), limitations=limits,
        source_ids=[x.source_id for x in prev.research.data.sources]))
