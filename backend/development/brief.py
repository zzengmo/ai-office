"""A single contract is used by the chooser, the build and the release gate."""
import re
from backend.shared.topics import apparel
from .games import classify, SUPPORTED, rules_for

PROJECTS = {
    "idle": ("독립 방치형 RPG", "자동 전투 · 레벨업 · 장비 강화 · 보스 · 저장 · 방치 보상"),
    "custom": ("AI 맞춤 웹 개발", "요구사항 설계 · 코드 작성 · 브라우저 테스트 · 자동 수정"),
    "runner": ("횡스크롤 러닝 게임", "자동 달리기 · 점프 · 슬라이드 · 별 수집 · 재도전"),
    "dodge": ("우주선 회피 게임", "좌우 조작 · 소행성 회피 · 생존 점수"),
    "bakery": ("붕어빵 가게 게임", "주문 · 굽기 · 뒤집기 · 판매 점수"),
    "collection": ("무료 수집 게임", "무료 뽑기 · 도감 · 중복 기록"),
    "quiz": ("객관식 퀴즈 게임", "정답 판정 · 해설 · 최종 점수 · 다시 풀기"),
    "apparel": ("의류 쇼핑몰 운영 + 사입 자료", "고객 상점 · 상품과 사진 등록 · 회원 · 옵션별 재고 · 주문 관리"),
    "cafe": ("카페 홈페이지", "메뉴 · 모의 주문 · 방문 예약"),
    "booking": ("예약 홈페이지", "서비스 · 날짜 선택 · 모의 예약"),
    "school": ("온라인 강의실", "강의 목록 · 학습 활동 · 진도 확인"),
    "interview": ("모의 면접 연습실", "질문 · 답변 점검 · 기록"),
    "estimate": ("견적 계산기", "수량과 단가 · 견적 비교"),
    "planner": ("주간 플래너", "목표 · 일정 · 진행률"),
    "shop": ("상품 판매 홈페이지", "상품 상세 · 장바구니 · 모의 주문"),
    "portfolio": ("개인 홈페이지", "소개 · 작업 분야 · 문의서 작성 · 외부 링크 선택"),
    "workspace": ("맞춤 기록 웹앱", "입력 양식 · 검색 · 기기 내 저장 · CSV 내보내기"),
    "features": ("서비스 체험 페이지", "기능 선택 · 입력 점검 · 결과 기록"),
}
PATTERNS = [
    ("interview",r"면접|interview"),
    ("cafe",r"카페|커피|식당|음식점|맛집|베이커리|레스토랑"),
    ("booking",r"예약|상담|레슨|클래스|대관"),
    ("school",r"교육|강의|학습|과외|학원|코딩 수업"),
    ("estimate",r"견적|제작 대행|인쇄|렌탈|주문 제작"),
    ("planner",r"루틴|운동|일정 관리|습관|플래너|챌린지"),
    ("portfolio",r"개인\s*(?:홈페이지|사이트)|포트폴리오|작가\s*소개|브랜드\s*소개|회사\s*소개"),
    ("shop",r"쇼핑|스토어|배송|구매|판매|구독|커머스|쇼핑몰"),
]


def contract(topic, live=False, fallback=None,ai_code=False):
    game, reason = classify(topic, {})
    kind = game
    if not kind:
        kind = "apparel" if apparel(topic) else next(
            (key for key, regex in PATTERNS if re.search(regex, topic, re.I)), fallback or "workspace")
    if kind in ("runner", "bakery", "dodge"):
        try:
            rules_for(kind, topic, {}, {}, "")
        except ValueError as error:
            reason = str(error)
    if kind == "quiz" and not live and re.search(r"역사|과학|영어|음악|상식|수도|동물|지리|인물",topic):
        reason = "주제별 문제 생성은 LIVE에서 지원합니다. DEMO 퀴즈는 산수 문제만 제공합니다."
    if live and (ai_code or reason or (kind=="workspace" and not re.search(r"기록|입출고|장부|가계부|일지",topic))):
        kind,reason="custom",""
    if reason:
        return dict(kind="unsupported", title="제작 범위 조정 필요", scope=reason,
                    detail=SUPPORTED, summary=reason+" "+SUPPORTED)
    title, scope = PROJECTS[kind]
    detail = "이 브라우저에서만 동작합니다. 실거래·회원 서버는 연결되지 않습니다."
    if kind=="custom":
        detail="LIVE 모델이 독립 실행형 웹 앱 또는 게임 소스를 작성합니다. 설계·제작·수정에 최대 4회 모델 호출 비용이 발생합니다. 외부 서버·실결제 연결은 제외됩니다."
    elif game:
        detail = "웹 실행 파일과 소스 ZIP을 제공합니다. 후원·제휴 링크를 추가할 수 있습니다. 광고와 정산은 별도 연결이 필요합니다."
        if kind == "quiz" and not live:
            title = "산수 퀴즈 게임 · DEMO"
    elif kind == "apparel":
        detail = ("LIVE에서 도매 자료를 검색합니다. " if live else "DEMO는 예시 사입 자료를 사용합니다. ") + "고객 화면과 운영 화면이 같은 재고·회원·주문 데이터를 사용합니다. 주문 요청은 접수되며 결제 연결은 별도로 필요합니다."
    elif kind == "workspace":
        detail = ("LIVE에서 업무별 입력 필드와 계산 규칙을 설계합니다. " if live else "DEMO는 기본 기록 양식을 씁니다. ") + detail
    return dict(kind=kind, title=title, scope=scope, detail=detail,
                summary=f"{title}  /  {scope}\n{detail}")
