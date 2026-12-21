"""Deterministic, clearly labelled sample handlers for the team demo."""

from __future__ import annotations

from backend.shared.contracts import AgentInput, AgentOutput, StageExecution
from backend.shared.workflow.runner import StageHandler

MSS_URL = (
    "https://www.mss.go.kr/site/smba/ex/bbs/View.do"
    "?bcIdx=1067126&cbIdx=86&parentSeq=1067126"
)
SME_AI_URL = "https://mss.go.kr/site/eng/ex/bbs/View.do?bcIdx=1060614&cbIdx=244"
NOTION_URL = "https://www.notion.com/product/agents"
ZAPIER_URL = "https://zapier.com/agents"


def _source(source_id: str, title: str, url: str, evidence: str) -> dict[str, str]:
    return {
        "source_id": source_id,
        "title": title,
        "url": url,
        "evidence": evidence,
        "retrieved_at": "2026-12-18",
    }


def demo_discover(_: AgentInput) -> StageExecution:
    data = {
        "candidates": [
            {
                "candidate_id": "candidate-01",
                "title": "1인 온라인 판매자용 상품·경쟁 리서치 도우미",
                "problem": "상품과 경쟁사를 직접 조사하고 사업 계획으로 정리하는 데 시간이 든다.",
                "target_customer": "전자상거래를 준비하거나 운영하는 1인 창조기업",
                "reason": "전자상거래업이 1인 창조기업 조사에서 가장 큰 업종 비중을 차지했다.",
                "source_ids": ["D1"],
            },
            {
                "candidate_id": "candidate-02",
                "title": "1인 교육 사업자용 수업·홍보 기획 도우미",
                "problem": "수업 구성, 채널별 홍보, 월 예산을 혼자 준비해야 한다.",
                "target_customer": "온라인 강사와 소규모 교육 사업자",
                "reason": "교육서비스업은 조사된 1인 창조기업 주요 업종 중 하나다.",
                "source_ids": ["D1"],
            },
            {
                "candidate_id": "candidate-03",
                "title": "프리랜서용 제안서·재무 사전 점검 도우미",
                "problem": "고객별 제안, 가격 가정, 비용을 한 번에 검토하기 어렵다.",
                "target_customer": "전문·과학·기술 분야 1인 사업자",
                "reason": "전문 서비스 사업자의 사업 계획과 수익 가정을 구조화하는 시나리오다.",
                "source_ids": ["D1", "D2"],
            },
        ],
        "sources": [
            _source(
                "D1",
                "2025년 1인 창조기업 실태조사 결과 발표",
                MSS_URL,
                "2023년 기준 1인 창조기업 1,162,529개, 전자상거래업 27.9%, 교육서비스업 17.1%.",
            ),
            _source(
                "D2",
                "SME AI adoption in Korea",
                SME_AI_URL,
                "2024년 조사 기준 중소기업 AI 활용률 28.7%, 대기업 48.8%.",
            ),
        ],
        "limitations": [
            "DEMO: 오프라인 예시 결과이며 실시간 검색이나 인터뷰로 검증하지 않았습니다.",
            "D1 통계는 1인 창조기업 법정 정의와 제외 업종에 한정되며 모든 1인 사업자 수와 같지 않습니다.",
        ],
    }
    return StageExecution(
        AgentOutput(
            summary="[DEMO] 시장 근거를 붙인 사업 아이디어 후보 3개 예시입니다.",
            data=data,
        )
    )


def demo_research(_: AgentInput) -> StageExecution:
    retrieved_at = "2026-12-18"
    data = {
        "business_name": "1인 창업자용 근거 기반 AI 사업기획",
        "problem": "초기 창업자가 시장 근거, 경쟁 비교, 수익 가정을 혼자 모아 실행 가능한 계획으로 정리하기 어렵다.",
        "solution": "사용자가 후보를 확정한 뒤 조사, 전략, 재무, 마케팅 결과를 순서대로 저장하고 한 보고서로 연결한다.",
        "target_segments": [
            "전자상거래를 준비하거나 운영하는 1인 창조기업",
            "온라인 교육서비스 사업자",
            "전문서비스 프리랜서와 예비 창업자",
        ],
        "market_findings": [
            {
                "claim": "2023년 기준 1인 창조기업 수는 1,162,529개로, 전년보다 15.4% 증가했다.",
                "source_ids": ["S1"],
            },
            {
                "claim": "2024년 조사에서 한국 중소기업의 AI 활용률은 28.7%였고 대기업은 48.8%였다.",
                "source_ids": ["S2"],
            },
        ],
        "competitors": [
            {
                "name": "Microsoft Copilot",
                "strength": "Microsoft 365 앱과 에이전트 빌더를 통해 기존 업무 도구와 연결된다.",
                "gap": "기획서에서 다루는 한국어 1인 창업 아이디어 검증 흐름은 별도 가설로 검증해야 한다.",
                "source_ids": ["S3"],
            },
            {
                "name": "Notion Agents",
                "strength": "Notion 지식과 연결 앱을 이용해 반복 업무와 팀 업데이트를 자동화한다.",
                "gap": "아이디어 후보 선택부터 사업계획 결과를 한 번에 만드는 수요는 인터뷰가 필요하다.",
                "source_ids": ["S4"],
            },
            {
                "name": "Zapier AI by Zapier",
                "strength": "다양한 앱의 트리거·액션과 AI 단계를 조합하는 자동화에 강하다.",
                "gap": "창업자에게 필요한 시장 가정과 근거를 검토하는 guided workflow는 미검증 차별화 가설이다.",
                "source_ids": ["S5"],
            },
        ],
        "sources": [
            _source(
                "S1",
                "2025년 1인 창조기업 실태조사 결과 발표",
                MSS_URL,
                "2023년 기준 사업체 수, 업종 구성, 창업 준비기간 관련 중기부 통계.",
            ),
            _source(
                "S2",
                "Notice of Recruitment for the 2025 Region-Led AI Transformation Project",
                SME_AI_URL,
                "중기부가 인용한 2024년 조사: 중소기업 AI 활용률 28.7%, 대기업 48.8%.",
            ),
            _source(
                "S3",
                "Microsoft Copilot for work",
                "https://www.microsoft.com/en/copilot/features/chat",
                "Copilot Chat, Microsoft 365 앱, Agent Builder 및 에이전트 사용 조건.",
            ),
            _source(
                "S4",
                "Notion Agents",
                NOTION_URL,
                "Notion 문서와 연결 앱을 사용하는 온디맨드·반복 업무 에이전트.",
            ),
            _source(
                "S5",
                "Build AI teammates with Zapier Agents",
                ZAPIER_URL,
                "사업 데이터와 다수 앱에 연결하는 Zapier AI 에이전트 제품 설명.",
            ),
        ],
        "limitations": [
            "DEMO: 고정 샘플 데이터입니다. 최신 검색 결과가 아니며 사업 수요를 입증하지 않습니다.",
            "중소기업 전체 AI 활용률은 1인 창업자만을 대상으로 한 수치가 아닙니다.",
            "경쟁 제품의 기능은 공식 제품 설명 기준이며 독립적인 품질 비교가 아닙니다.",
            "가격 지불 의사와 제품 적합성은 잠재 고객 인터뷰로 확인해야 합니다.",
        ],
    }
    return StageExecution(
        AgentOutput(
            summary="[DEMO] 출처·한계가 표시된 시장조사 예시입니다.",
            data=data,
        )
    )


def _demo_strategy(_: AgentInput) -> StageExecution:
    return StageExecution(
        AgentOutput(
            summary="[DEMO] 전략 결과 예시입니다. 실제 고객 검증 전 가정입니다.",
            data={
                "value_proposition": "아이디어를 출처가 붙은 시장 검토와 실행 계획으로 연결한다.",
                "customer_segments": ["1인 온라인 판매자", "온라인 교육 사업자"],
                "revenue_model": "가격은 사용자 인터뷰와 파일럿을 거쳐 검증한다.",
                "swot": {
                    "strengths": ["역할별 결과를 한 프로젝트에 보존"],
                    "weaknesses": ["초기 데이터와 신뢰도에 의존"],
                    "opportunities": ["중소기업 AI 활용 격차"],
                    "threats": ["대형 생산성 플랫폼의 에이전트 기능 확장"],
                },
                "mvp_features": [
                    "후보 3개 제안과 근거 출처 표시",
                    "사용자 확정 후 순차 실행",
                    "결과 조회와 업무 인계 이력",
                ],
                "pricing_assumptions": [
                    {"price_krw": 0, "monthly_customers": 0, "basis": "DEMO: 가격 검증 전"}
                ],
                "risks": [
                    {
                        "risk": "출처가 실제 주장을 뒷받침하지 않을 수 있음",
                        "mitigation": "출처 문구와 한계를 함께 보이고 사용자 검토를 받음",
                    }
                ],
                "source_ids": ["S1", "S2", "S3", "S4", "S5"],
                "limitations": ["DEMO: 전략 가정이며 사용자 인터뷰·경쟁 테스트를 하지 않았습니다."],
            },
        )
    )


def _demo_finance(_: AgentInput) -> StageExecution:
    return StageExecution(
        AgentOutput(
            summary="[DEMO] 예시 단위경제 결과입니다. 실제 견적이 아닙니다.",
            data={
                "period": "monthly",
                "currency": "KRW",
                "price_krw": 10000,
                "monthly_customers": 50,
                "fixed_costs": [
                    {"name": "hosting", "amount_krw": 150000},
                    {"name": "marketing", "amount_krw": 100000},
                ],
                "variable_cost_per_customer_krw": 1000,
                "revenue_krw": 500000,
                "cost_krw": 300000,
                "profit_krw": 200000,
                "break_even_customers": 28,
                "assumptions": ["DEMO: 가격, 고객 수, 비용은 계산 형식을 위한 임의 입력입니다."],
                "limitations": ["실제 공급자 견적, 세금, 수수료, 고객 수 자료가 반영되지 않았습니다."],
            },
        )
    )


def _demo_marketing(_: AgentInput) -> StageExecution:
    return StageExecution(
        AgentOutput(
            summary="[DEMO] 채널·캠페인 결과 예시입니다.",
            data={
                "persona": "혼자 온라인 사업을 준비하고 검증하는 예비 창업자",
                "brand_message": "아이디어에서 근거 있는 실행 계획까지.",
                "channels": [
                    {"name": "founder communities", "plan": "사용 사례와 무료 진단 공개", "budget_krw": 0}
                ],
                "monthly_budget_krw": 0,
                "campaigns": [
                    {"title": "아이디어 검증 체크리스트", "content": "가설과 확인할 근거를 한 페이지로 정리"}
                ],
                "ad_copy": ["사업 아이디어를 출처가 있는 계획으로 정리해 보세요."],
                "kpis": [
                    {"name": "candidate_confirmation_rate", "target": "측정 전", "measurement": "확정한 프로젝트 / 전체 탐색"},
                    {"name": "report_completion_rate", "target": "측정 전", "measurement": "완료 보고서 / 확정 프로젝트"},
                ],
                "source_ids": ["S1", "S2"],
                "limitations": ["DEMO: 채널 반응과 비용은 측정하지 않았습니다."],
            },
        )
    )


def _demo_report(_: AgentInput) -> StageExecution:
    markdown = (
        "# [DEMO] 1인 창업자용 근거 기반 AI 사업기획\n\n"
        "아이디어 후보를 사용자 확인 후 조사·전략·재무·마케팅 순으로 연결하는 예시 보고서입니다.\n\n"
        "## 확인 전\n시장 수요, 가격, 전환율, 실제 재무 값은 조사 또는 고객 인터뷰로 확인해야 합니다."
    )
    return StageExecution(
        AgentOutput(
            summary="[DEMO] 기존 단계 결과를 조합한 최종 보고서 예시입니다.",
            data={
                "title": "[DEMO] 1인 창업자용 근거 기반 AI 사업기획",
                "sections": [
                    {
                        "heading": "사업 개요",
                        "body": "아이디어 탐색부터 사업계획 보고서까지 연결하는 한국어 업무 흐름 가설.",
                    },
                    {
                        "heading": "검증 필요",
                        "body": "수요, 지불 의사, 반복 사용, 결과 신뢰도를 잠재 고객과 검증해야 합니다.",
                    },
                ],
                "markdown": markdown,
                "source_ids": ["S1", "S2", "S3", "S4", "S5"],
                "limitations": ["DEMO: 이 문서에는 실제 검색·고객 검증·시장 규모 추정이 포함되지 않습니다."],
            },
        )
    )


def build_demo_handlers() -> dict[str, StageHandler]:
    return {
        "discover": demo_discover,
        "research": demo_research,
        "strategy": _demo_strategy,
        "finance": _demo_finance,
        "marketing": _demo_marketing,
        "report": _demo_report,
    }


def build_unimplemented_handler(task_key: str) -> StageHandler:
    def fail(_: AgentInput) -> StageExecution:
        raise RuntimeError(
            f"{task_key} 실제 Agent가 아직 연결되지 않았습니다. "
            "팀 담당 모듈을 WorkflowRunner handlers에 등록하세요."
        )

    return fail

