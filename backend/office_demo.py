"""Local preview using the confirmed project, with explicitly simulated costs."""
from .strategy.business import Strategy

NOTICE="무료 시연 · 입력한 주제로 작성하며 시장조사와 재무 수치는 가상 예시입니다."


def discover(x):
    prompt=x.input["prompt"].strip()
    title=prompt[:300]
    return dict(summary="[DEMO] "+title,data=dict(candidates=[
        dict(candidate_id="candidate-01",title=title,problem="사업 주제와 대상 고객을 확인하세요.",
             target_customer="",reason="아래에서 수정한 내용을 사업계획서에 반영합니다.")],
        sources=[],limitations=[NOTICE]+(["사업 주제는 앞 300자만 가져왔습니다."] if len(prompt)>300 else [])))


def research(x):
    title=x.input["selected_idea"].strip()
    customer=x.input.get("target_customer") or "대상 고객 미정"
    return dict(summary=f"{title} · {customer}",data=dict(
        business_name=title,problem=f"{customer}의 구매 동기와 기존 대안의 불편을 확인해야 합니다.",
        solution=f"{title}의 주요 기능이나 상품 한 가지를 먼저 제공하고 반응을 수집합니다.",
        target_segments=[customer],market_findings=[],competitors=[],sources=[],
        limitations=["실제 수요, 경쟁사, 가격은 조사하지 않았습니다."]))


def strategy(ctx):
    r=ctx["previous_results"]["research"]["data"]
    title=r["business_name"]
    plan=Strategy(value_proposition=f"{title} · 소규모 판매로 첫 구매 의사 확인",
        customer_segments=r["target_segments"],revenue_model="건별 판매 가정",
        swot=dict(strengths=["적은 수량으로 반응 확인 가능"],weaknesses=["판매 단가 검증 전"],
                  opportunities=["재구매 수요 조사"],threats=["고객 확보 비용 상승 가능성"]),
        mvp_features=[f"{title} 시범 판매","구매 후기 수집"],
        pricing_assumptions=dict(price_krw=10000,monthly_customers=100,basis="업종 공통 시연 수치"),
        risks=[dict(risk="실제 수요 부족",mitigation="사전 신청과 결제 건수를 구분해 집계")],
        source_ids=[],limitations=["유료 전환율 확인 필요"])
    return dict(summary=plan.value_proposition,data=plan.model_dump())


def marketing(req):
    title=req.input.selected_idea
    customer=req.previous_results.research.data.target_segments[0]
    limit=req.previous_results.finance.data.limit
    return dict(summary=f"{title} 초기 구매자 모집", data=dict(
        persona=customer,brand_message=f"{title} 시범 판매를 시작합니다.",
        channels=[dict(name="관심사 커뮤니티",budget_krw=0,plan="운영자 승인 후 소개 글 게시"),
                  dict(name="온라인 광고",budget_krw=min(100000,limit),plan="예산 범위에서 두 문안 비교")],
        campaigns=[dict(title="첫 구매 모집",content="2주간 문의와 결제를 채널별 집계")],
        ad_copy=[f"{title}의 첫 고객을 모집합니다.",f"{title} 이용 방법과 가격을 먼저 확인해 보세요."],
        kpis=[dict(name="첫 구매",target="월 30명",measurement="첫 결제 고객 수 집계")],
        source_ids=[],limitations=["광고 성과는 가정입니다."]))
