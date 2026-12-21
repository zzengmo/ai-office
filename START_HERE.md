# AI OFFICE 실행 안내

프로젝트 루트에서 원하는 실행 파일 한 개를 여세요. 서버는 이 PC의 127.0.0.1과 8000번 포트를 사용합니다.

| 실행 파일 | 시작 화면 | 데이터 |
| --- | --- | --- |
| AI OFFICE.exe | Godot에서 실행 방식 선택 | DEMO 또는 LIVE |
| START_DEMO.bat | Godot 사무실과 서버 콘솔 | 로컬 DEMO |
| START_WEB.bat | 웹 프로젝트 목록 | 로컬 DEMO |
| START_LIVE_OFFICE.bat | 실제 AI를 사용하는 Godot 사무실 | LIVE |
| START_LIVE.bat | 실제 AI를 사용하는 웹 프로젝트 목록 | LIVE |
| OPEN_REPORTS.bat | 실행 중인 서버의 최근 완료 보고서 또는 목록 | 서버가 꺼져 있으면 DEMO |

배치 파일로 시작했을 때는 콘솔을 열어 두세요. 사용을 마치면 콘솔에서 Ctrl+C로 서버를 종료한 뒤 다른 모드로 전환하세요. LIVE는 루트 .env의 OPENAI_API_KEY와 TAVILY_API_KEY를 사용합니다. 입력한 사업 내용이 해당 서비스에 전송되고 사용료가 발생합니다. 실행 중인 업무가 중단되면 다음 실행 때 실패로 표시하며 중단된 단계부터 다시 시도할 수 있습니다.

## 발표용 시연

1. AI OFFICE.exe에서 ‘대학생 취업 준비를 위한 면접 연습’을 입력하고 **DEMO · 무료 예시로 체험**을 선택하세요. 키 두 개가 설정되어 있으면 LIVE도 선택할 수 있습니다. DEMO는 입력 주제에 맞춘 규칙과 가상 수치를 사용합니다.
2. 후보를 선택하고 사업 주제를 ‘AI 면접 연습’, 초기 예산을 3,000,000원으로 확정하세요. 추적 버튼으로 담당 직원에게 카메라를 이동할 수 있습니다.
3. 재무 검토에서 초기 비용과 수요 감소 시 손익을 비교한 뒤 검토 후 안을 승인하세요.
4. 분석 보드에서 시장, 전략, 손익, 마케팅, 근거, 사용량을 확인하세요. 사업계획서에서 상세 화면을 열면 인쇄 또는 PDF 저장이 가능합니다.
5. 개발 부서에서 웹 체험을 열고 면접 답변을 입력하세요. 이전 프로젝트와 월 손익을 비교하려면 프로젝트 메뉴의 비교 버튼을 사용하세요.
6. 쇼츠 스튜디오에서 제안받은 문장을 수정하고 세로 영상을 만드세요. 완성본의 MP4와 SRT를 내려받을 수 있습니다.

## 게임 사업 예시

‘붕어빵 플래시게임 만들어서 웹으로 사업’을 입력하고 첫 후보에서 주제를 확인한 뒤 재무안을 승인하세요. 개발 부서의 웹 데모에서 반죽과 속을 채우고 초록색 표시가 뜰 때 뒤집어 판매할 수 있습니다. ‘웹 가챠게임’은 무료 수집 도감으로 열립니다. 두 게임은 브라우저에서 실행되는 HTML5 체험판입니다.

프로젝트 목록에서 **원문으로 새로 시작**을 누르면 기존 질문을 새 입력창으로 가져옵니다. LIVE는 검색과 모델 분석을 실행합니다. 웹 체험은 지원하는 유형을 기반으로 구성하며, 지원 범위 밖의 주제는 기능 체험 화면을 제공합니다.

## YouTube 연결

Google Cloud에서 YouTube Data API v3를 활성화하고 데스크톱 앱용 OAuth 클라이언트 JSON을 발급받으세요. 파일을 %LOCALAPPDATA%\AI Office\youtube-client.json 경로에 둔 다음 CONNECT_YOUTUBE.bat를 실행하세요. 동의가 끝나면 같은 폴더에 토큰이 저장됩니다. 이 두 파일은 개인 계정에만 보관하세요. [Google 데스크톱 OAuth 안내](https://developers.google.com/youtube/v3/guides/auth/installed-apps)

LIVE에서 완성한 영상을 확인한 다음 비공개 업로드 버튼을 누르세요. 업로드 후 성과 업데이트 버튼으로 조회수, 좋아요, 댓글 수와 확인 시각을 저장합니다. 전송 상태가 불분명하면 중복 업로드를 막기 위해 해당 영상의 재전송을 잠급니다. 이 경우 YouTube Studio에서 기록을 먼저 확인하세요.

## 설치 및 관리

이 PC에 구성된 Python 3.11 가상환경은 AI_Jaemoo\.venv입니다. 새 환경에서는 루트 requirements.txt를 설치하고 engine 폴더에 Godot 4.8 Windows 실행 파일을 두세요. 웹 화면 검수에는 Chrome 또는 Edge가 필요합니다. 쇼츠는 Windows 한국어 음성, 맑은 고딕, 패키지에 포함된 FFmpeg를 사용합니다.

DEMO와 LIVE 데이터는 각각 backend/data/office_demo.db와 backend/data/ai_office.db에 저장합니다. 생성물은 backend/data/prototypes 및 backend/data/shorts에서 관리합니다. 로컬 DB, 생성물, .env는 Git에서 제외됩니다.

AI_OFFICE_MODEL_RATES_JSON에 사용하는 모델의 백만 토큰당 입력·출력 요율을 등록하면 사용량 화면에서 추정 비용을 확인할 수 있습니다. 선택 설정 AI_OFFICE_MAX_CALLS와 AI_OFFICE_MAX_USD는 다음 모델 업무 시작 전에 저장된 누적량을 확인합니다. 한 단계에서 여러 번 호출하거나 월 실적을 재검토하면 설정값을 넘을 수 있습니다. [요율 형식](backend/shared/usage/README.md)
