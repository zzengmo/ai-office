# AI OFFICE Backend - 4인 통합

공통기획서 v0.2의 9쪽 폴더 구조와 20~24쪽 JSON/API 계약을 기준으로 1번 Godot, 2번 시장조사·공통 저장소, 3번 전략·재무 및 4번 마케팅·보고서를 연결했습니다. 재무 대안 검토·승인과 월 실적 재검토는 공통 API를 확장하여 구현했습니다.

## 구성

- research/planning/market_research.md: 최신 공개 근거를 사용한 시장·경쟁 조사, 고객 가설, 인터뷰 질문, MVP 판단
- research/prompts/: 아이디어 탐색과 시장조사용 한국어 Prompt와 입력 예시(EXAMPLE_USER_PROMPT)
- research/search/tavily.py: 출처 탐색 어댑터
- research/agent.py: Tavily 검색 + LangChain/OpenAI 구조화 결과 어댑터
- strategy/와 finance/: 3번 패키지의 전략·재무 분석 및 3개안 비교/재검토 로직
- shared/contracts/: 모든 Agent 입력·결과 JSON 필드 계약
- shared/database/: 프로젝트·업무·결과·인계 이벤트·모델 설정·사용량·월 실적 테이블 및 SQLite 연결
- shared/workflow/runner.py: 확인 전 탐색 → 사용자 확정 → research → strategy → finance 대안 승인 → marketing → report
- marketing/과 report/: 4번 마케팅 예산 검증, 캠페인·KPI, 기존 결과를 조합하는 보고서
- shared/integrations/member03.py와 member04.py: 역할별 모듈을 공통 runner에 연결
- ../godot/: 1번 가상 사무실과 HTTP 상태·결과·이벤트 연결
- shared/models/: 팀 공통 모델 ID와 reasoning 옵션 목록
- shared/usage/: 호출별 토큰과 설정된 요율에 따른 선택적 비용 추정
- shared/repository.py: 프로젝트, 단계 상태, 결과, 인계 이력, 사용량 조회
- shared/demo.py: 실제 호출을 하지 않는 명시적 DEMO 샘플 핸들러
- main.py: FastAPI 앱 진입점

프로젝트 루트의 기존 .env, requirements.txt, db/, 노트북 파일은 이 구현에서 수정하지 않습니다. 기본 DB 경로는 backend/data/ai_office.db입니다. AI_OFFICE_DB_PATH로 바꿀 수 있습니다.

## 실행

프로젝트 루트에서 run_backend.bat를 실행합니다. 첫 실행은 Python 가상환경과 의존성을 준비합니다. 수동 실행은 다음과 같습니다.

    python -m pip install -r backend/requirements.txt
    python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

Godot 4.8에서 godot/project.godot를 가져오고 F5를 누른 뒤 서버 연결(http://127.0.0.1:8000)을 사용합니다. 실제 API 호출 시 run_backend.bat live를 사용합니다.

기본값은 DEMO입니다. 자동으로 API를 호출하거나 비용을 만들지 않습니다. 모든 샘플 결과는 [DEMO] 요약과 limitations에 표시됩니다. API 문서는 /docs에서 확인할 수 있습니다.

### 실제 검색·모델 호출

실시간 조사 모듈은 프로젝트 루트 .env 또는 서버 환경 변수에서 아래 값을 읽습니다.

    AI_OFFICE_DEMO_MODE=0
    OPENAI_API_KEY=...
    TAVILY_API_KEY=...
    AI_OFFICE_MODEL_RATES_JSON=...

실제 모드에서는 탐색·시장조사 질문과 검색 근거가 Tavily 및 OpenAI API로 전송됩니다. 모델 호출에 따른 요금은 계정·모델 설정에 따릅니다. AI_OFFICE_MODEL_RATES_JSON에는 현재 계정에서 확인한 모델별 input_per_million_usd와 output_per_million_usd를 설정합니다. 요율이 없으면 estimated_cost_usd는 NULL입니다. API 키를 코드나 응답에 기록하지 않습니다.

실제 모드에서는 3번 전략·재무 Agent가 연결됩니다. 재무 단계는 같은 30·60·100·150% 수요 시나리오로 대안 3개를 비교하고 최대 3회 재검토한 뒤 사용자 승인을 기다립니다. 승인 후 marketing 단계가 이어집니다. 프로젝트 완료 뒤에는 월 실적을 등록해 예측 차이를 저장하고 재검토할 수 있습니다. 4번 마케팅은 승인된 재무 범위 안에서 캠페인을 작성하고 보고서는 기존 네 부서 결과만 조합합니다. 실제 시연에는 계정에서 허용된 모델 ID와 API 키가 필요합니다. API 호출 없는 시연은 DEMO 모드에서 확인합니다.

## 공통 실행 규칙

1. POST /projects가 프로젝트와 discover 태스크를 생성합니다.
2. 후보 생성 결과를 저장하고 상태를 awaiting_confirmation으로 바꿉니다.
3. POST /projects/{id}/confirm이 후보 선택을 검증한 뒤 다섯 정식 태스크를 한 트랜잭션으로 생성합니다.
4. 재무 태스크는 사업전략 3개를 비교하고 비용·손익을 검산한 뒤 before/final 선택을 기다립니다.
5. 사용자가 finance/approve를 호출하면 선택한 재무안을 저장하고 marketing 태스크를 재개합니다.
6. 완료된 프로젝트는 finance/actuals에 월 실적을 입력해 예측 차이를 비교하고 다음 재무안을 다시 검토할 수 있습니다.
7. Runner가 선행 결과 저장 후 다음 태스크를 시작합니다. 실패하면 후속 queued 태스크를 skipped로 바꾸고 프로젝트를 failed로 끝냅니다.
8. 결과 저장, 업무 상태 변경, result_saved 이벤트는 같은 SQLite 트랜잭션에서 처리합니다.
9. 결과 전달은 원본 result_id, 발신·수신 task, event ID로 남깁니다.
10. 결과·상태 조회는 SQLite만 읽습니다. 조회/재접속으로 LLM을 다시 호출하지 않습니다.

기본 네 역할 모델은 GPT-6 Luna / low입니다. 실제 모드에서는 계정의 모델 목록과 공통 카탈로그를 대조합니다. 보고서에는 model_id와 reasoning_effort가 null이며 LLM 없이 기존 결과를 조합합니다.

## API

| Method | Path | 용도 |
|---|---|---|
| GET | /health | 서버 준비 상태 |
| GET | /models | 공통 모델 선택 목록 |
| POST | /projects | 원 질문으로 탐색 프로젝트 생성 |
| POST | /projects/{id}/confirm | 후보·고객·예산 확정 및 정식 실행 시작 |
| GET | /projects/{id}/finance/review | 재무 비교안·검토·실적 이력 |
| POST | /projects/{id}/finance/approve | 재무 검토 전(before) 또는 수정안(final) 확정 |
| POST | /projects/{id}/finance/actuals | 완료 프로젝트의 월 실적 입력 및 예측 재검토 |
| GET | /projects | 프로젝트 목록 |
| GET | /projects/{id}/status | 상태, 0~100 진행률, 태스크 |
| GET | /projects/{id}/results/{task_key} | 완료한 태스크 결과 조회 |
| GET | /projects/{id}/events?after_id=0&limit=100 | 업무 시작·저장·인계·실패 이벤트 |
| GET | /projects/{id}/usage | 역할·모델별 호출, 토큰, 확인 가능한 비용 |

재무 승인 요청은 `{"choice":"before"}` 또는 `{"choice":"final"}`을 보냅니다. 실적 재검토 후에는 기존 안을 유지하려면 `{"choice":"keep"}`도 사용할 수 있습니다. 월 실적 예시는 다음과 같습니다.

    {"month":"2026-12","customers":40,"sales":400000,"fixed":400000,"variable":200000,"note":"월 결산"}

결과 JSON 계약은 shared/contracts/를 기준으로 합니다. 정식 결과는 기획서 10-F~H의 summary/data 계약을 사용합니다. pricing_assumptions는 객체입니다. 재무 비교 대안, 승인 버전, 실적 차이는 별도 finance_reviews 및 finance_actuals 테이블과 /finance/review API로 제공됩니다. 상태 응답의 awaiting_finance_approval은 재무 확장 단계입니다. 진행률은 정식 업무 5개를 기준으로 계산합니다. 월 실적 재승인 결과는 사업계획서에 다음 달 기준으로 추가되며 이전 마케팅 계획은 당초 기준의 기록입니다.

