# 2번 담당자에게 드리는 요청

확정한 사업을 조사할 때 경쟁사 가격과 초기 창업비, 월 고정비, 고객당 변동비도 함께 검색해 주세요. 예를 들어 카페는 메뉴 가격·임차료·장비비·재료 원가율을, 구독 서비스는 경쟁사 요금제·서버비·API 단가를 확인해 주세요. 지역, 시점, 통화, 단위와 적용 조건을 함께 적어 주세요.

## 기존 시장조사에 연결하기
정식 research 단계에서 시스템 프롬프트를 만들 때 아래 두 줄을 추가합니다. discover 단계에서는 호출하지 않습니다.

    from backend.finance.cost_search import request_text
    system_prompt += "\n" + request_text(ctx["input"])

기존 조사 함수가 input.prompt를 읽는 구조라면 대신 공통 실행기에서 다음처럼 호출해도 됩니다. 두 방법 중 하나만 적용합니다.

    from backend.finance.cost_search import research_with_costs
    result = research_with_costs(ctx, research.run)

market_findings에 claim과 source_ids를 넣고 sources의 S번호와 연결합니다. 확인하지 못한 비용은 limitations에 적습니다. 별도 DB 컬럼은 필요 없습니다. 실제 검색 도구와 저장은 기존 research 단계가 담당합니다. 요청문을 추가하는 것만으로 모든 자료가 확보되지는 않습니다.

## 3번 재무에서 추가 검색
finance.run(ctx)는 서버 환경 변수 TAVILY_API_KEY가 있으면 고정비와 변동비를 따로 조회합니다. 기존 S번호를 유지하고 재무에서 추가 인용한 F번호와 URL은 finance.data.assumptions에 남깁니다. 4번 보고서에서 이 배열을 재무 섹션에 포함해 주세요. F번호는 research.source_ids로 옮기지 않습니다.
