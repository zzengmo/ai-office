# AI OFFICE · 3번 전략과 재무

## API 키 입력

프로젝트 루트의 .env 파일에 TAVILY_API_KEY와 OPENAI_API_KEY를 각각 입력합니다. Tavily 검색만 시험하려면 Tavily 키만 입력하면 됩니다. .env는 Git에서 제외됩니다. 키를 채팅이나 화면 캡처로 공유하지 마세요.


## 전략 분석 5개 기능

run_demo.bat를 실행하면 가상 검색 자료와 고정 응답으로 demo_strategy.md와 demo_result.json을 갱신합니다. 실제 실행은 아래 live.py 명령을 사용합니다. 현재 폴더에 strategy_프로젝트ID.md와 같은 이름의 상세 JSON이 생성되며 동일 프로젝트 재실행 시 덮어씁니다.

전략 검색은 확정한 주제와 조사된 경쟁사명으로 가격·기능을 찾고 고객 수요·불만·진입 장벽을 따로 찾습니다. 전략 2회, 재무 2회로 전체 추가 검색은 최대 4회입니다. --search-mode는 두 단계에 적용됩니다. 검색에 실패한 경우에도 auto는 기존 근거를 사용할 수 있습니다. 검색 자료는 검토용이며 원문의 정확성은 별도 확인이 필요합니다.

다섯 평가 항목은 1점(장애가 큼), 2점(불리), 3점(혼재), 4점(유리), 5점(여러 근거가 유리함을 뒷받침)입니다. 모델이 항목별로 판단하며 Python이 합계에 4를 곱합니다. 출처나 점수가 한 항목이라도 없으면 종합 점수는 null입니다. 경쟁사별 가격과 강점, 대응 방안, 위험 신호와 대응, 30·60·90일 실행 목표도 상세 자료에 포함합니다.

공통 실행기에서는 details = {}를 만든 뒤 result = strategy.run(ctx, details=details)로 호출하세요. result는 기존 10-G 규격이고 details는 별도 상세 자료입니다. 기존 DB에 자동 저장되지 않으므로 전체 상세 화면이 필요하면 2번과 별도 전달 경로를 연결하세요. S번호는 기존 조사, T번호는 전략 추가 검색, F번호는 재무 추가 검색입니다. 전략과 재무 폴더를 함께 배포하세요.
## 업종별 조사와 비용 재검색

- make_request.bat에서 주제를 입력하면 2번에게 전달할 research_request.txt가 갱신됩니다. 자동 연결은 TEAM02.md를 참고하세요.
- search_costs.bat는 TAVILY_API_KEY를 환경 변수에서 읽고 실제 검색만 수행합니다. 결과는 search_preview.json에 덮어씁니다. 미리보기는 별도 검색이며 이후 분석은 자료를 새로 조회합니다.
- live.py와 finance.run(ctx)는 기본적으로 확정 주제를 Tavily에 보내 고정비와 변동비를 각각 한 번 검색합니다. 요청당 최대 3건을 참고하며 별도 검색 비용이 발생할 수 있습니다. API 키는 파일에 저장하지 마세요.
- 기본 auto에서는 검색에 실패하면 한계에 이유를 남기고 기존 자료로 계속합니다. --search-mode required는 두 검색 중 하나라도 실패하거나 자료가 없으면 재무 단계를 중단합니다. off는 추가 검색을 생략합니다. 코드에서는 search_mode 키워드로 지정합니다.
- 검색 결과는 참고 자료입니다. 출처 번호의 존재와 링크를 검사하며 해당 금액이 실제 자료와 일치하는지는 원문 검토가 필요합니다.

28쪽짜리 v0.2의 10-F, 10-G, 10-H 기준. Python 3.12에서 검증했다.

## 예시 실행
바탕화면 AI_Jaemoo에서 run_demo.bat를 더블클릭한다. sample.json에 담긴 가상의 시장조사와 모델 응답을 LangChain에 넣는다. 네트워크 호출이 없고 실행할 때마다 demo_result.json을 갱신한다. 고객 수를 바꾸려면 strategy → pricing_assumptions → monthly_customers를 고쳐 저장하고 다시 실행한다. 예시에서는 질문 문구만 바꿔도 응답은 고정된다.

다른 PC에 압축을 풀었으면 Python 3.12가 있는 프로젝트 루트에서 먼저 실행한다.

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m unittest discover -s backend/tests -v

## 실제 실행
2번이 완료한 조사 결과를 sample.json의 context 객체와 같은 형태로 research_ctx.json에 저장한다. 파일 최상위에 project_id, input, previous_results, model_id, reasoning_effort가 들어간다. 전략 모델은 계정에서 사용할 수 있는 도구 호출 지원 모델로 지정한다. OPENAI_API_KEY가 환경 변수로 설정된 서버에서 아래 명령을 실행하면 실제 API 비용이 발생한다.

    .venv\Scripts\python.exe -X utf8 live.py research_ctx.json

재무 모델은 기본적으로 전략과 동일하다. 별도 지정은 --finance-model과 --finance-effort 옵션을 사용한다. 출력은 터미널 JSON이다.

## 팀 연결
공통 실행기는 프로젝트 루트에서 from backend import strategy, finance로 불러온다. 두 폴더를 함께 복사한다. 전략과 재무의 모델 설정은 각 단계의 ctx에 담는다.

1. strategy.run(ctx)로 시장조사 자료를 분석한다. 실제 조사 출처 ID가 일치하는지 검사한다. 출처 내용의 사실 여부는 조사 단계에서 확인한다.
2. 2번이 결과를 저장하고 다음 ctx의 previous_results.strategy에 summary와 data를 넣는다. research도 유지한다.
3. finance.run(ctx)로 월 비용 가정을 받고 Python으로 검산한다. 월 손익은 초기 자금 잔액과 별개다. 가격이 변동비 이하이면 손익분기 고객 수는 null이다.
4. 4번은 finance.data.fixed_costs에서 name이 marketing인 금액의 합만 월 마케팅 상한으로 사용한다.

두 함수는 callbacks=[팀의 LangChain 콜백]을 선택적으로 받는다. 사용량 집계와 저장, 실패 상태 처리, 인계 이벤트는 공통 실행기가 담당한다. 검증 실패 시 예외가 전달된다. sample.json과 demo_result.json은 실서비스 데이터로 저장하지 않는다.
