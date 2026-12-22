# 결과물 제작 · 검수 기록

## 2026-12-22

- **전체 회귀 검사**에서 기존 82건과 신규 10건이 통과했습니다. 명령은 `AI_Jaemoo\.venv\Scripts\python.exe -B -X utf8 test_office.py --suite`입니다.
- **Godot 4.8**에서 프로젝트를 화면 없이 열고 종료했습니다. 인증서 저장소에 접근할 수 있는 실행 환경에서 오류 없이 끝났습니다.
- **실제 브라우저**에서 별도 임시 DB로 의류 창업과 웹게임 흐름을 확인했습니다. 상품·가격 수정, 사입 금액 계산, 모바일 주문서 생성, 러닝 게임 점프, 소스 ZIP과 실행 파일 일치를 점검했습니다.
- **기존 프로젝트 호환성**은 로컬 DB를 읽기 전용으로 열어 만든 임시 복사본에서 확인했습니다. 회피 게임으로 잘못 분류된 러닝 프로젝트를 다시 열자 기존 버전을 보존하고 러닝 게임을 추가했습니다. AI 호출 횟수는 늘지 않았습니다.
- **보호 동작**으로 검수 실패 시 재검사, 수정본 실패 시 이전 버전 유지, 지원하지 않는 게임 차단, 상품별 재고 소진, 공개본 무결성 및 중복 배포 방지를 확인했습니다.
- **외부 연동**은 모의 응답으로 확인했습니다. 이번 변경에서 실제 유료 모델, 공급처 거래, 실결제, 인터넷 배포는 실행하지 않았습니다. 실제 계정과 배포 서비스의 동작은 별도 확인이 필요합니다.

## 변경 위치

| 범위 | 파일 |
| --- | --- |
| 아이디어 확정과 표시 | `backend/app.py`, `backend/shared/topics.py`, `backend/shared/repository.py`, `backend/shared/workflow/runner.py`, `backend/development/brief.py` |
| 의류 조사와 게임 규칙 | `backend/research/agent.py`, `backend/strategy/details.py`, `backend/strategy/feedback.py`, `backend/strategy/prompts/__init__.py`, `backend/development/games.py` |
| 제작 · 검수 · 공개 | `backend/development/` 아래 HTML과 `__init__.py`, `design.py`, `runtime.py`, `sourcing.py`, `checks.py`, `publish.py` |
| 화면 | `ai-office-main/Office.gd`, `backend/home.html`, `backend/desk.py`, `backend/desk.html` |
| 추가 테스트 | `backend/tests/test_delivery.py` |

실행용 예시는 이 PC의 `backend/data/showcase/apparel`과 `backend/data/showcase/runner`에 있습니다. 두 폴더의 `index.html`은 서버 없이 열 수 있습니다.
