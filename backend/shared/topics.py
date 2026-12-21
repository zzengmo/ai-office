"""Recognize supported interactions from the confirmed topic, before sales keywords."""
import re
from dataclasses import dataclass


def game_kind(topic):
    if re.search(r"피하|피해|피할|피하면서|회피|dodge|avoid", topic, re.I) and re.search(
        r"우주선|운석|소행성|유성|장애물|혜성|meteor|asteroid|obstacle", topic, re.I
    ):
        return "dodge"
    if not re.search(r"게임|game|오락", topic, re.I):
        return ""
    if re.search(r"붕어\s*빵|잉어\s*빵|타이야키", topic):
        return "bakery"
    if re.search(r"가챠|뽑기|수집형|gacha", topic, re.I):
        return "collection"
    return ""


def game_request(topic):
    if re.search(r"보드\s*게임\s*카페|게임\s*(?:개발\s*)?(?:학원|강의|레슨|예약|대여|커뮤니티|쇼핑몰)", topic):
        return False
    return bool(game_kind(topic) or re.search(r"게임|오락|games?\b|\bRPG\b", topic, re.I))


@dataclass(frozen=True)
class Profile:
    audience: str
    problem: str
    features: tuple[str, ...]
    metric: str
    channel: str


def profile(topic):
    kind = game_kind(topic)
    if kind == "dodge":
        return Profile("짧게 기록에 도전하는 모바일·PC 이용자",
                       "설치 없이 손쉬운 조작으로 반사 신경을 시험하고 싶다.",
                       ("키보드·터치로 우주선 이동", "소행성 충돌과 남은 생명 표시", "생존 시간 득점과 재도전"),
                       "첫 비행 후 재도전 비율", "아케이드 게임 커뮤니티")
    if kind == "bakery":
        return Profile("짧게 즐길 요리 게임을 찾는 모바일·PC 이용자",
                       "긴 설치 과정 없이 바로 한 판을 즐기고 싶다.",
                       ("붕어빵 반죽과 속 채우기", "굽기 타이밍에 맞춰 뒤집기", "주문 완성과 연속 성공 점수"),
                       "한 판 완료 후 재도전 비율", "캐주얼 게임 커뮤니티")
    if kind == "collection":
        return Profile("수집과 도감 완성을 즐기는 웹게임 이용자", "짧은 시간에 새 아이템을 모으는 재미를 원한다.",
                       ("무료 뽑기", "획득 확률 안내", "수집 도감과 중복 기록"),
                       "도감 완성 비율", "수집 게임 커뮤니티")
    if re.search(r"면접|interview", topic, re.I):
        return Profile("모의면접을 준비하는 구직자", "혼자서는 직무별 답변을 점검하기 어렵다.",
                       ("직무 선택", "모의 질문", "답변 검토와 기록"), "답변 완료율", "취업 커뮤니티")
    if re.search(r"카페|커피|디저트|베이커리", topic):
        return Profile("방문 전 메뉴를 고르는 인근 고객", "방문 전에 메뉴와 이용 조건을 확인하기 어렵다.",
                       ("추천 메뉴", "주문 확인", "방문 예약"), "예약 완료율", "지역 커뮤니티")
    if re.search(r"예약|대관|상담", topic):
        return Profile("이용 시간을 미리 정하려는 고객", "빈 시간 확인과 예약 확정에 시간이 걸린다.",
                       ("서비스 비교", "시간 선택", "예약 확인"), "예약 전환율", "지역 커뮤니티")
    if re.search(r"게임|game", topic, re.I):
        return Profile("브라우저 게임 이용자", "설치 없이 바로 게임의 재미를 확인하고 싶다.",
                       (topic[:45]+" 핵심 규칙", "점수와 난이도", "재도전 동선"), "재도전율", "게임 커뮤니티")
    return Profile(topic[:32]+"에 관심 있는 초기 고객", topic[:45]+"의 이용 가치와 비용을 먼저 확인하고 싶다.",
                   (topic[:40]+" 이용 안내", "핵심 기능 체험", "결과 확인"), "체험 완료율", "관심사 커뮤니티")
