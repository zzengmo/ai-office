from typing import Literal
from pydantic import Field
from .business import Record, Strategy, Risk, Text

AXES = ("시장 수요", "경쟁 우위", "수익화 가능성", "실행 가능성", "성장 가능성")
Level = Literal["낮음", "중간", "높음"]


class Rating(Record):
    axis: Literal["시장 수요", "경쟁 우위", "수익화 가능성", "실행 가능성", "성장 가능성"]
    score: int | None = Field(ge=1, le=5)
    reason: Text
    refs: list[Text]


class Rival(Record):
    name: Text
    target: Text
    price: Text
    strength: Text
    gap: Text
    response: Text
    refs: list[Text] = Field(min_length=1)


class Hazard(Risk):
    likelihood: Level
    impact: Level
    signal: Text


class Milestone(Record):
    day: Literal[30, 60, 90]
    goal: Text
    action: Text
    criterion: Text


class GameRules(Record):
    kind: Literal["idle", "bakery", "dodge", "runner", "quiz", "collection", "unsupported"]
    seconds: int | None = Field(default=None, ge=5, le=600)
    lives: int | None = Field(default=None, ge=1, le=5)
    points: int | None = Field(default=None, ge=1, le=1000)
    difficulty: Literal["easy", "normal", "hard"] = "normal"


class Plan(Strategy):
    game_rules: GameRules | None = None
    risks: list[Hazard] = Field(min_length=1)
    ratings: list[Rating]
    competitors: list[Rival]
    roadmap: list[Milestone]


def evaluate(plan, sources):
    if sorted(x.day for x in plan.roadmap) != [30, 60, 90]:
        raise ValueError("로드맵에 30·60·90일이 각각 필요합니다.")
    if sorted(x.axis for x in plan.ratings) != sorted(AXES):
        raise ValueError("다섯 평가 항목을 한 번씩 작성하세요.")
    for risk in plan.risks:
        risk.source_ids = list(dict.fromkeys(risk.source_ids))
        if any(not ref.startswith(("S","T")) or ref not in sources for ref in risk.source_ids):
            raise ValueError("위험에 등록되지 않은 출처가 있습니다.")
    for row in plan.ratings + plan.competitors:
        if set(row.refs) - sources.keys():
            raise ValueError("전략에 등록되지 않은 출처가 있습니다.")
    for row in plan.ratings:
        if not row.refs:
            row.score = None
    plan.ratings.sort(key=lambda x: AXES.index(x.axis))
    plan.roadmap.sort(key=lambda x: x.day)
    levels = {"낮음":1, "중간":2, "높음":3}
    plan.risks.sort(key=lambda x: levels[x.likelihood]*levels[x.impact], reverse=True)
    values = [x.score for x in plan.ratings if x.score is not None]
    return sum(values)*4 if len(values) == 5 else None


def deliver(plan, total, sources, notes, queries):
    data = plan.model_dump(exclude={"ratings","competitors","roadmap","risks","game_rules"})
    data["risks"] = [dict(risk=f"{x.risk} (가능성 {x.likelihood}, 영향 {x.impact})",
                          source_ids=x.source_ids, mitigation=f"조기 신호 · {x.signal} / 대응 · {x.mitigation}") for x in plan.risks]
    cited = {ref for x in plan.ratings + plan.competitors for ref in x.refs}
    cited.update(ref for risk in plan.risks for ref in risk.source_ids)
    data["source_ids"] = sorted(set(data["source_ids"]) | {i for i in cited if i.startswith("S")})
    data["limitations"].extend(notes)
    data["limitations"].extend(f"전략 검색 참고 [{i}] {sources[i]['url']}" for i in sorted(cited) if i.startswith("T"))
    if not plan.competitors:
        data["limitations"].append("비교할 경쟁사 근거가 부족합니다.")
    if total is None:
        data["limitations"].append("타당성 종합 평가 보류 · " + ", ".join(x.axis for x in plan.ratings if x.score is None))
    base = Strategy.model_validate(data)
    label = "평가 보류" if total is None else f"{total}/100점"
    p = base.pricing_assumptions
    result = {"summary":f"{base.value_proposition} · 월 {p.price_krw:,}원 × {p.monthly_customers:,}명 가정 · 타당성 {label}",
              "data":base.model_dump()}
    detail = plan.model_dump(include={"ratings","competitors","roadmap","risks"})
    if plan.game_rules:
        detail["game_rules"] = plan.game_rules.model_dump(exclude_none=True)
    detail.update(total=total, sources=sources, search_queries=queries, limitations=data["limitations"])
    return result, detail

