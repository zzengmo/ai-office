# AI OFFICE Backend - 담당 2번

범위는 backend/research/와 backend/shared/입니다. 기획서 v0.2의 2번 산출물인 아이디어·시장조사, SQLite 공통 저장/조회, 팀 공통 실행 순서를 담았습니다.

## 구성

- research/planning/market_research.md: 최신 공개 근거를 사용한 시장·경쟁 조사, 고객 가설, 인터뷰 질문, MVP 판단
- research/prompts/: 아이디어 탐색과 시장조사용 한국어 Prompt와 입력 예시(EXAMPLE_USER_PROMPT)
- research/search/tavily.py: 출처 탐색 어댑터
- research/agent.py: Tavily 검색 + LangChain/OpenAI 구조화 결과 어댑터
- shared/contracts/: 모든 Agent 입력·결과 JSON 필드 계약
- shared/database/: 프로젝트·업무·결과·인계 이벤트·모델 설정·사용량 테이블 및 SQLite 연결
- shared/workflow/runner.py: 확인 전 탐색 → 사용자 확정 → research → strategy → finance → marketing → report
- shared/models/: 팀 공통 모델 ID와 reasoning 옵션 목록
- shared/usage/: 호출별 토큰과 설정된 요율에 따른 선택적 비용 추정
- shared/repository.py: 프로젝트, 단계 상태, 결과, 인계 이력, 사용량 조회
- shared/demo.py: 실제 호출을 하지 않는 명시적 DEMO 샘플 핸들러
- main.py: FastAPI 앱 진입점

프로젝트 루트의 기존 .env, requirements.txt, db/, 노트북 파일은 이 구현에서 수정하지 않습니다. 기본 DB 경로는 backend/data/ai_office.db입니다. AI_OFFICE_DB_PATH로 바꿀 수 있습니다.

## 실행

프로젝트 루트에서 다음 명령을 실행합니다.

    python -m pip install -r backend/requirements.txt
    uvicorn backend.main:app --reload

기본값은 DEMO입니다. 자동으로 API를 호출하거나 비용을 만들지 않습니다. 모든 샘플 결과는 [DEMO] 요약과 limitations에 표시됩니다. API 문서는 /docs에서 확인할 수 있습니다.

### 실제 검색·모델 호출

실시간 조사 모듈은 프로젝트 루트 .env 또는 서버 환경 변수에서 아래 값을 읽습니다.

    AI_OFFICE_DEMO_MODE=0
    OPENAI_API_KEY=...
    TAVILY_API_KEY=...
    AI_OFFICE_MODEL_RATES_JSON=...

실제 모드에서는 탐색·시장조사 질문과 검색 근거가 Tavily 및 OpenAI API로 전송됩니다. 모델 호출에 따른 요금은 계정·모델 설정에 따릅니다. AI_OFFICE_MODEL_RATES_JSON에는 현재 계정에서 확인한 모델별 input_per_million_usd와 output_per_million_usd를 설정합니다. 요율이 없으면 estimated_cost_usd는 NULL입니다. API 키를 코드나 응답에 기록하지 않습니다.

실제 모드에서는 팀 3·4번 Agent가 연결되지 않은 단계가 실패하도록 구성합니다. WorkflowRunner에 팀별 핸들러를 등록하면 동일한 데이터 계약과 실행 순서를 사용할 수 있습니다. 예시 시연을 원하면 DEMO 모드 그대로 실행합니다.

## 공통 실행 규칙

1. POST /projects가 프로젝트와 discover 태스크를 생성합니다.
2. 후보 생성 결과를 저장하고 상태를 awaiting_confirmation으로 바꿉니다.
3. POST /projects/{id}/confirm이 후보 선택을 검증한 뒤 다섯 정식 태스크를 한 트랜잭션으로 생성합니다.
4. Runner가 선행 결과 저장 후 다음 태스크를 시작합니다. 실패하면 후속 queued 태스크를 skipped로 바꾸고 프로젝트를 failed로 끝냅니다.
5. 결과 저장, 업무 상태 변경, result_saved 이벤트는 같은 SQLite 트랜잭션에서 처리합니다.
6. 결과 전달은 원본 result_id, 발신·수신 task, event ID로 남깁니다.
7. 결과·상태 조회는 SQLite만 읽습니다. 조회/재접속으로 LLM을 다시 호출하지 않습니다.

기본 모델 ID와 역할 이름은 기획서 v0.2를 따릅니다. 실제 계정에서 모델 ID와 reasoning effort 지원 여부를 확인한 후 선택해야 합니다. 보고서 단계는 별도 LLM 호출 없이 기존 결과를 조합하는 자리로 둡니다.

## API

| Method | Path | 용도 |
|---|---|---|
| GET | /health | 서버 준비 상태 |
| GET | /models | 공통 모델 선택 목록 |
| POST | /projects | 원 질문으로 탐색 프로젝트 생성 |
| POST | /projects/{id}/confirm | 후보·고객·예산 확정 및 정식 실행 시작 |
| GET | /projects | 프로젝트 목록 |
| GET | /projects/{id}/status | 상태, 0~100 진행률, 태스크 |
| GET | /projects/{id}/results/{task_key} | 완료한 태스크 결과 조회 |
| GET | /projects/{id}/events?after_id=0&limit=100 | 업무 시작·저장·인계·실패 이벤트 |
| GET | /projects/{id}/usage | 역할·모델별 호출, 토큰, 확인 가능한 비용 |

결과 JSON 계약은 shared/contracts/를 기준으로 합니다. summary와 data 외 임의 키를 추가하지 않고, 공통 규격을 바꿀 때는 모든 팀이 먼저 합의합니다.

