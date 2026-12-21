"""가상 사업 자료. 실측 데이터와 출처를 꾸며내지 않습니다."""
from .inputs import MODEL_ID
from uuid import uuid4


def sample(limit=100000):
    def result(summary, **data):
        return dict(summary=summary,data=data)
    research=result("대학생의 첫 면접 연습",business_name="면접한걸음",problem="연습 상대를 찾기 어려움",
        solution="혼자 하는 모의면접과 답변 피드백",target_segments=["졸업반 대학생"],
        market_findings=[],competitors=[],sources=[],limitations=["가상 사업 예시. 시장 근거 미확인"])
    strategy=result("첫 체험부터 피드백 제공",value_proposition="질문별 답변 개선",customer_segments=["첫 면접 준비생"],
        revenue_model="월 구독",swot=dict(strengths=["반복 연습"],weaknesses=["인지도"],opportunities=[],threats=[]),
        mvp_features=["첫 면접 무료 체험"],pricing_assumptions=dict(price_krw=10000,monthly_customers=100,basis="가정"),
        risks=[dict(risk="이탈",mitigation="다음 질문 추천")],source_ids=[],limitations=["가격 검증 전"])
    finance=result("월간 시뮬레이션",period="monthly",currency="KRW",price_krw=10000,monthly_customers=100,
        fixed_costs=[dict(name="server",amount_krw=200000),dict(name="marketing",amount_krw=limit)],
        variable_cost_per_customer_krw=2000,revenue_krw=1000000,cost_krw=400000+limit,profit_krw=600000-limit,
        break_even_customers=(200000+limit+7999)//8000,assumptions=["월 100명 가정"],limitations=[])
    return dict(project_id=str(uuid4()),input=dict(prompt="취업 지원 창업",selected_idea="대학생 AI 모의면접",
        target_customer="취업 준비 대학생",budget_krw=1000000),previous_results=dict(research=research,strategy=strategy,finance=finance),
        model_id=MODEL_ID,reasoning_effort=None)


def draft():
    return dict(summary="졸업반 학생의 첫 면접 체험을 모집합니다.",data=dict(
        persona="모의면접 파트너를 찾는 졸업반 학생",brand_message="내일의 면접을 오늘 한 번 연습하세요.",
        channels=[dict(name="교내 게시판",budget_krw=0,plan="관리자 승인 후 체험 링크 게시"),
                  dict(name="인스타그램",budget_krw=100000,plan="답변 개선 전후 영상으로 체험 유도")],
        campaigns=[dict(title=t,content=c) for t,c in [
            ("1주 · 모집","홍보 게시판에서 신청 수 집계"),("2주 · 실험","두 문안의 체험률 비교"),
            ("3주 · 개선","이탈이 높은 첫 질문 수정"),("4주 · 검토","채널별 완료 수 비교 후 다음 달 배정 결정")]],
        ad_copy=["연습할 상대가 없나요? 지금 무료로 한 번 연습해 보세요.","혼자서도 답변을 점검할 수 있어요. 지금 무료로 한 번 연습해 보세요."],
        kpis=[dict(name="첫 면접 완료",target="월 30명",measurement="링크별 첫 완료 사용자 집계")],
        source_ids=[],limitations=["모의 캠페인"]))
