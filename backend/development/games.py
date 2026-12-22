"""Convert a confirmed game idea and optional LIVE strategy into local rules."""
import re

from pydantic import ValidationError

from backend.shared.topics import game_kind, game_request
from backend.strategy.details import GameRules


SUPPORTED = "독립 방치형 RPG, 횡스크롤 러닝, 퀴즈, 붕어빵 굽기, 우주선 장애물 회피, 무료 뽑기 도감을 지원합니다."
DIFFICULTY = {"easy": "쉬움", "normal": "보통", "hard": "어려움"}
EXTRA_MECHANICS = re.compile(
    r"멀티\s*플레이|[2-9]\s*인\s*(?:용|대전|협동)?|두\s*명\s*대전|대전|슈팅|총알\s*발사|"
    r"미사일\s*발사|보스전|3\s*D|전투|multiplayer|pvp|shooter", re.I
)


def classify(topic, proposed):
    """Honor explicit mechanics even when the model proposes an easier game."""
    if not game_request(topic):
        return "", ""
    if game_kind(topic)=="idle" and not re.search(r"멀티|대전|3\s*D|pvp|실시간\s*협동",topic,re.I):
        return "idle", ""
    if EXTRA_MECHANICS.search(topic):
        return "unsupported", "요청한 추가 조작이나 대전 규칙은 현재 구현 범위를 벗어납니다."
    kind = game_kind(topic)
    if kind == "runner" and re.search("붕어빵.*굽|우주선|소행성|가챠|2단 점프|이단 점프",topic):
        return "unsupported", "결합된 장르나 추가 점프는 지원하지 않습니다."
    if not kind:
        return "unsupported", "확정 주제에서 지원하는 조작을 식별할 수 없습니다."
    if proposed and proposed.get("kind") == kind:
        try:
            GameRules.model_validate(proposed)
        except ValidationError:
            return "unsupported", "전략에서 받은 게임 규칙을 확인할 수 없습니다."
    if kind not in ("bakery", "collection", "dodge", "runner", "quiz"):
        return "unsupported", "이 게임의 조작과 득점 규칙을 구현할 수 없습니다."
    return kind, ""


def parse_rules(text, kind):
    changes = {}
    if EXTRA_MECHANICS.search(text):
        raise ValueError("추가 조작이나 대전 규칙은 지원하지 않습니다.")
    if re.search(r"[-−]\s*\d+\s*(?:초|분|점|개)|\d+\.\d+\s*(?:초|분|점|개)", text):
        raise ValueError("시간, 점수와 생명 수는 양의 정수로 입력하세요.")
    if match := re.search(r"(?<![\d.])(\d+)\s*(초|분)(?!\s*(?:마다|당|에\s*\d+\s*점))", text):
        seconds = int(match[1]) * (60 if match[2] == "분" else 1)
        if not 5 <= seconds <= 600:
            raise ValueError("제한 시간은 5초부터 600초까지 설정할 수 있습니다.")
        changes["seconds"] = seconds
    if re.search(r"무제한|시간\s*제한\s*없|끝없이|무한\s*(?:모드|생존)", text):
        if kind not in ("dodge","runner"):
            raise ValueError("시간 제한 없는 생존 모드는 장애물 회피 게임에서 지원합니다.")
        changes["seconds"] = None
    if match := re.search(r"(?:목숨|생명|라이프|기회)(?:\s*수)?(?:은|는|이|가|을|를)?\s*[:=]?\s*(\d+)|(\d+)\s*(?:개의?\s*)?(?:목숨|생명|라이프)", text):
        if kind not in ("dodge","runner"):
            raise ValueError("생명 수는 장애물 회피 게임에서 설정할 수 있습니다.")
        lives = int(match[1] or match[2])
        if not 1 <= lives <= 5:
            raise ValueError("생명 수는 1개부터 5개까지 설정할 수 있습니다.")
        changes["lives"] = lives
    if match := re.search(r"(?<![\d.,])(\d[\d,]*)\s*점(?!포)", text):
        points = int(match[1].replace(",", ""))
        if not 1 <= points <= 1000:
            raise ValueError("기본 점수는 1점부터 1,000점까지 설정할 수 있습니다.")
        changes["points"] = points
    for label, pattern in (("easy", "쉬운|쉬움|쉽게|느리게|초보|easy"),
                           ("hard", "어렵게|어려운|어려움|빠르게|하드|hard"),
                           ("normal", "보통|기본 난이도|normal")):
        if re.search(pattern, text, re.I):
            changes["difficulty"] = label
            break
    return changes


def rules_for(kind, topic, proposed, previous, request):
    rules = dict(seconds=60 if kind == "bakery" else None,
                 difficulty="normal", points=100 if kind == "bakery" else 10)
    if kind in ("dodge","runner"):
        rules["lives"] = 3 if kind == "runner" else 1
    if proposed.get("kind") != kind:
        proposed = {}
    for key in rules:
        if proposed.get(key) is not None:
            rules[key] = proposed[key]
    rules.update(parse_rules(topic, kind))
    rules.update(previous)
    if request:
        changes = parse_rules(request, kind)
        if not changes:
            raise ValueError("시간, 난이도, 기본 점수 또는 회피 게임의 생명 수를 지정해 주세요.")
        rules.update(changes)
    return rules


def describe(kind, rules):
    level = DIFFICULTY[rules["difficulty"]]
    limit = f"{rules['seconds']}초" if rules["seconds"] else "무제한"
    if kind == "bakery":
        return [f"{limit} 동안 굽기", f"주문당 {rules['points']}점", f"굽기 난이도 {level}"]
    if kind == "runner":
        return ["자동 달리기", "점프 · 슬라이드", f"별당 {rules['points']}점", f"생명 {rules['lives']}개", limit, level]
    return ["방향키 또는 터치", f"생명 {rules['lives']}개", f"{limit} 생존",
            f"초당 {rules['points']}점", f"난이도 {level}"]

