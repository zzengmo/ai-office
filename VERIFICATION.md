# AI OFFICE 안정화 및 검증 기록

2026-12-21 · Windows · Godot 4.8 · Python 3.11

## 적용 범위

- 전략 위험의 S·T 인용을 검증하고 승인, 마케팅, 보고서와 자료실까지 전달합니다. 예전 출처 필드가 없는 위험도 읽을 수 있습니다. 기존 자료에서 이미 사라진 출처는 복원할 수 없습니다.
- 탐색과 조사 응답이 파싱되지 않으면 한 번 더 요청하고 두 시도의 사용량을 기록합니다. 전략·재무는 구조화 응답 수정을 허용하고 실행 횟수를 제한합니다. 조사 자료가 3건 미만이면 보충 검색을 합니다. 대안 세 개 모두 자금이 부족하면 축소안을 한 차례 요청합니다. 마케팅은 승인 예산과 출처 검증에 실패하면 한 차례 수정합니다.
- 단계별 선행 결과와 출력 스키마를 검사합니다. 마케팅과 보고서를 시작하기 전 승인 단가와 고객 수가 일치하는지 검토합니다. DB별 실행 잠금, 서버 재시작 후 중단 처리, 저장된 결과를 활용한 재시도를 추가했습니다.
- Godot에 분석 보드, 카메라 추적, 직원 동작 효과, 검색·진행 말풍선과 재시도 화면을 연결했습니다. 한글 조합 중 Enter·Esc, 팝업 포커스, 예산·실적의 정수 범위와 천 단위 표시 처리를 보강했습니다.
- 웹에서 프로젝트 생성, 후보 선택, 사업별 손익 비교, 사용량 조회가 가능합니다. 견적과 주간 루틴 웹 체험을 추가했습니다.
- 쇼츠 스튜디오는 사업 자료를 기반으로 문장을 제안합니다. Windows 한국어 음성, FFmpeg 렌더링, SRT 자막, 비공개 업로드와 영상별 성과 조회를 지원합니다. 성과 업데이트는 사용자가 실행합니다.

## 검증 결과

| 항목 | 확인 결과 |
| --- | --- |
| 전체 오프라인 테스트 | 기존 69개와 추가 9개, 총 78개 통과. 마지막 실행 39.829초 |
| 통합 스크립트 | 데모 생성부터 승인, 보고서, 월 실적 재검토 통과. 위험의 S1·T3 인계와 인용 확인 |
| 실제 Luna 첫 실행 | 승인과 최종 보고서, 프로토타입 통과. 11회 호출, 입력 160,108개, 출력 14,950개 |
| 실제 Luna 최종 실행 | 변경한 응답 검증 적용 후 같은 흐름 통과. 8회 호출, 입력 123,671개, 출력 10,859개 |
| Godot | 숫자 입력·한글 문자열·포커스 복귀·분석 보드 6개 탭·추적 검사 통과. 실제 로컬 HTTP로 후보 선택, 300만 원 예산, 재무 승인, 보고서, 개발 패널 확인 |
| 데스크톱 실행기 | AI OFFICE.exe로 임시 DB에서 DEMO 서버와 Godot 구동, 창 응답 및 종료 후 8000번 포트 해제 확인 |
| 웹 | 프로젝트 생성, 후보 선택, 비교, 보고서 메뉴 11개 확인. 8가지 웹 체험 유형의 브라우저 검사 통과 |
| 영상 | 1080×1920 MP4, 약 12.06초. 한국어 음성 합성, SRT 생성, 데스크톱 1440px과 모바일 390px 뷰포트 및 브라우저 재생 확인 |
| YouTube | 모의 클라이언트로 비공개 설정, 중복 업로드 차단, 통계 누락 처리 확인 |
| 기존 데이터 | SQLite quick_check 통과. 시작 전 백업과 프로젝트, 업무, 결과, 메모, 프로토타입 이력, 사용량 테이블 동일 |

실제 API 실행은 별도 임시 DB와 가상 면접 서비스 주제를 사용했습니다. 두 번의 모델 호출 합계는 19회이며 입력 283,779토큰, 출력 25,809토큰입니다. 계정 요율이 설정되어 있지 않아 비용은 확인하지 못했습니다. 검색 API의 이용량과 요금은 별도로 집계됩니다.

## 다시 검증하기

프로젝트 루트 PowerShell에서 실행합니다. 앞 네 명령은 오프라인 검사입니다. 마지막 명령은 실제 계정에 사용료가 발생합니다.

~~~powershell
& .\AI_Jaemoo\.venv\Scripts\python.exe -B -X utf8 test_office.py --suite
& .\AI_Jaemoo\.venv\Scripts\python.exe -B -X utf8 test_office.py
& .\AI_Jaemoo\.venv\Scripts\python.exe -B -X utf8 test_sources_flow.py
& .\engine\Godot_v4.8-stable_win64_console.exe --headless --path ai-office-main --script res://Tests/OfficeSmoke.gd --quit-after 120
& .\AI_Jaemoo\.venv\Scripts\python.exe -B -X utf8 test_office.py --live
~~~

## 남은 검증과 제약

- 실물 키보드에서 한글 IME 조합 중 마우스로 다른 입력란을 누르거나 Enter로 확정할 때의 동작은 사용자 환경에서 확인이 필요합니다.
- YouTube OAuth 클라이언트와 계정 토큰이 없어 실제 업로드와 채널 조회는 미검증입니다. [연결 방법](START_HERE.md)
- API 사용 한도는 업무 경계에서 누적량을 검사합니다. 실제 계정의 과금 상한은 별도입니다. 인증이나 사용자별 접근 권한이 필요한 다중 사용자 배포와 장기 부하 검증은 남아 있습니다.
- 샌드박스에서는 Windows 음성 합성 및 프로세스 생성에 제약이 있어 로컬 실행으로 검증했습니다. 시연 환경은 Windows 한 대와 로컬 서버입니다.

## 변경 파일

이번 작업 직전 백업과 비교했으며 줄바꿈 차이, 가상환경, 캐시와 로컬 생성물은 제외했습니다. 이 기록 파일은 목록에서 제외합니다.

### 수정 31개

- `.gitignore`
- `START_HERE.md`
- `ai-office-main/Characters/Employee.gd`
- `ai-office-main/Charts/Amounts.gd`
- `ai-office-main/Connection/Projects.gd`
- `ai-office-main/Office.gd`
- `ai-office-main/Panels/Kit.gd`
- `backend/app.py`
- `backend/desk.html`
- `backend/desk.py`
- `backend/development/prototype.html`
- `backend/development/runtime.py`
- `backend/marketing/__init__.py`
- `backend/marketing/inputs.py`
- `backend/report/sections/__init__.py`
- `backend/requirements.txt`
- `backend/research/agent.py`
- `backend/shared/contracts/__init__.py`
- `backend/shared/workflow/runner.py`
- `backend/strategy/analysis/__init__.py`
- `backend/strategy/business/__init__.py`
- `backend/strategy/details.py`
- `backend/strategy/feedback.py`
- `backend/strategy/prompts/__init__.py`
- `backend/strategy/report.py`
- `backend/tests/test_development.py`
- `backend/trace.py`
- `launch.py`
- `requirements.txt`
- `test_office.py`
- `test_sources_flow.py`

### 추가 10개

- `CONNECT_YOUTUBE.bat`
- `START_LIVE_OFFICE.bat`
- `ai-office-main/Panels/Dashboard.gd`
- `ai-office-main/Tests/OfficeSmoke.gd`
- `backend/home.html`
- `backend/shorts/__init__.py`
- `backend/shorts/render.py`
- `backend/shorts/voice.ps1`
- `backend/shorts/youtube.py`
- `backend/tests/test_stabilization.py`
