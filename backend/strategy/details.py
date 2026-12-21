from typing import Literal
from pydantic import Field, model_validator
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
    @model_validator(mode='before')
    @classmethod
    def ignore_empty_source_list(cls, value):
        if isinstance(value, dict) and value.get('source_ids') == []:
            return {k:v for k,v in value.items() if k != 'source_ids'}
        return value

    likelihood: Level
    impact: Level
    signal: Text


class Milestone(Record):
    day: Literal[30, 60, 90]
    goal: Text
    action: Text
    criterion: Text


class Plan(Strategy):
    risks: list[Hazard] = Field(min_length=1)
    ratings: list[Rating]
    competitors: list[Rival]
    roadmap: list[Milestone]


def evaluate(plan, sources):
    if sorted(x.day for x in plan.roadmap) != [30, 60, 90]:
        raise ValueError("로드맵에 30·60·90일이 각각 필요합니다.")
    if sorted(x.axis for x in plan.ratings) != sorted(AXES):
        raise ValueError("다섯 평가 항목을 한 번씩 작성하세요.")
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
    data = plan.model_dump(exclude={"ratings","competitors","roadmap","risks"})
    data["risks"] = [dict(risk=f"{x.risk} (가능성 {x.likelihood}, 영향 {x.impact})",
                          mitigation=f"조기 신호 · {x.signal} / 대응 · {x.mitigation}") for x in plan.risks]
    cited = {ref for x in plan.ratings + plan.competitors for ref in x.refs}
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
    detail.update(total=total, sources=sources, search_queries=queries, limitations=data["limitations"])
    return result, detail
