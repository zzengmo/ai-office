"""업종별 조사 요청과 재무 단계의 독립 검색. DB에는 쓰지 않는다."""
import re
from copy import deepcopy
from ..strategy.search import collect, tavily

CATEGORIES = [
    (r"쇼츠|유튜브|영상 제작|숏폼|youtube|shorts", "영상 제작 건당 판매 단가", "영상 편집 프로그램 월 구독료 공식 요금", "편당 영상 편집 외주 단가 음악 라이선스 비용"),
    (r"카페|커피|식당|음식|베이커리|디저트", "메뉴 판매가", "점포 임차료 인건비 장비 구입비", "식재료 원가율 포장비"),
    (r"쇼핑몰|이커머스|온라인 판매|스마트스토어", "상품 판매가", "쇼핑몰 이용료 창고 임대료", "매입 원가 택배비 판매 수수료"),
    (r"개발|앱|플랫폼|온라인 서비스|구독|AI|SaaS|면접", "월 구독 요금제", "클라우드 서버 월 요금 운영비", "API 사용 단가 결제 수수료"),
    (r"학원|과외|교육", "월 수강료", "강의실 임대료 강사료", "학생당 교재비 결제 수수료"),
]


def plan(info):
    idea = " ".join(info["selected_idea"].split())[:95]
    if not idea:
        raise ValueError("확정한 주제가 필요합니다.")
    price, fixed, variable = next(
        (row[1:] for row in CATEGORIES if re.search(row[0], idea, re.I)),
        ("경쟁사 판매 단가", "창업비 월 임대료 고정 운영비", "고객당 원가 수수료"))
    return [f"{idea} {item} 가격 근거" for item in (price, fixed, variable)]


def request_text(info):
    return ("확정한 사업의 재무 분석을 위해 아래 항목도 검색해 주세요.\n- "
            + "\n- ".join(plan(info)) +
            "\n일회성 창업비, 월 고정비, 단위당 변동비, 경쟁사 가격을 구분하세요. "
            "금액, 통화, 단위, 지역, 기준 시점, 적용 조건을 확인 가능한 범위에서 market_findings.claim에 적고 "
            "source_ids로 실제 research.sources의 S번호에 연결하세요. sources에는 source_id, title, url, "
            "evidence, retrieved_at을 포함하세요. 확인되지 않은 값은 limitations에 적고 추측하지 마세요. "
            "기존 JSON 구조를 유지하세요.")


def research_with_costs(ctx, research_run, **kwargs):
    """2번 runner에서 기존 research.run 대신 호출. 원본 prompt와 DB는 변경하지 않음."""
    local = deepcopy(ctx)
    local["input"]["prompt"] += "\n\n" + request_text(local["input"])
    return research_run(local, **kwargs)


def lookup(info, search=tavily, mode="auto"):
    return collect(zip(("고정비","변동비"), plan(info)[1:]), search, mode, "F", "재무")

