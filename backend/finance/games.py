"""Transparent web-game sensitivity model. A unit is one sustained DAU for 30 days."""
import re
from pydantic import Field
from backend.shared.contracts import StrictModel
from .loop import Option, score


class Drivers(StrictModel):
    views: int = Field(ge=0, le=100, strict=True)
    ecpm: int = Field(ge=0, le=1000000, strict=True)
    monthly_ratio: int = Field(ge=1, le=30, strict=True)
    payers_per_thousand: int = Field(ge=0, le=1000, strict=True)
    spend: int = Field(ge=0, le=1000000, strict=True)


class Assumptions(Drivers):
    dau: int = Field(ge=0, le=1000000, strict=True)
    fixed: int = Field(ge=0, le=10**9, strict=True)
    marketing: int = Field(ge=0, le=10**9, strict=True)
    unit: int = Field(ge=0, le=10**9, strict=True)


def defaults(topic, options=()):
    # Do not turn the budget into a cost or assume an unknown cost is free.
    free = re.search(r"광고\s*(?:없이|없는|제외)|무광고|광고\s*금지",topic)
    paid = re.search(r"결제|인앱|아이템\s*판매|부분\s*유료",topic) and not re.search("결제 없|무과금",topic)
    available = [o for o in options if sum(c.amount_krw for c in o.fixed)>0 and not re.search("권리|라이선스",o.name)]
    item = available[0] if available else None
    fixed = sum(c.amount_krw for c in item.fixed if c.name!="marketing") if item else 0
    ad = sum(c.amount_krw for c in item.fixed if c.name=="marketing") if item else 0
    return Assumptions(dau=100,views=0 if free else 3,ecpm=3000,monthly_ratio=4,
                       payers_per_thousand=10 if paid else 0,spend=5000,
                       fixed=min(fixed or 30000,10**9),marketing=min(ad,10**9),
                       unit=min(item.unit,10**9) if item else 0)


def breakdown(a):
    # Round each stream to whole won per DAU so finance, reports and the UI reconcile.
    ads=(30*a.views*a.ecpm+500)//1000
    sales=(a.monthly_ratio*a.payers_per_thousand*a.spend+500)//1000
    n=a.dau
    price=ads+sales
    return dict(ads=ads*n, purchases=sales*n, price=price, revenue=price*n,
                cost=a.fixed+a.marketing+a.unit*n, profit=(price-a.unit)*n-a.fixed-a.marketing,
                breakeven=(a.fixed+a.marketing+price-a.unit-1)//(price-a.unit) if price>a.unit else None)


def scenario(a):
    rows=[]
    for name,rate in (("보수적",50),("기준",100),("낙관적",200)):
        adjusted=a.model_copy(update={"dau":a.dau*rate//100})
        rows.append(dict(label=name,dau=adjusted.dau,**breakdown(adjusted)))
    return dict(inputs=a.model_dump(), rows=rows)


def version(a,budget,startup=None,name="웹게임 수익 가설"):
    b=breakdown(a)
    basis=(f"검증 전 가정 · 일일 활성 사용자 {a.dau:,}명. 일 광고 {a.views}회 × 30일 × eCPM {a.ecpm:,}원 ÷ 1,000. "
           f"월 사용자 배수 {a.monthly_ratio} × 결제율 {a.payers_per_thousand/10:g}% × 월 결제자당 {a.spend:,}원. "
           f"광고 {b['ads']:,}원 + 아이템 {b['purchases']:,}원. 각 수익원은 DAU 한 명당 원 단위 반올림. "
           f"월 고정비 {a.fixed:,}원과 홍보비 {a.marketing:,}원, DAU당 월 변동비 {a.unit:,}원도 확인 필요.")
    o=Option(name=name,action="원작 자산 없이 독립 웹게임을 공개하고 방문·재방문과 광고 노출을 측정한다.",
             price=b["price"],customers=a.dau,startup=startup,unit=a.unit,market=2,growth=2,
             fixed=[dict(name="서버·운영비 가정",amount_krw=a.fixed),dict(name="marketing",amount_krw=a.marketing)],
             basis=basis,tradeoff="시장 예측·확정 수익이 아닙니다. 광고 승인, 개발 인건비, 수수료와 이용률 확인 필요.")
    v=score(o,budget,max(1,b["cost"],b["revenue"]))
    v["game"]=scenario(a)
    v["flags"].append("월 고객 수는 일일 활성 사용자(DAU), 단가는 DAU 1명당 월 매출로 환산합니다.")
    return v


def apply(state, proposals):
    # Keep alternatives available for audit. Do not let a no-revenue proposal win on zeros.
    a=defaults(state["idea"],proposals if not state["demo"] else ())
    state["original_options"]=state["options"]
    state["options"]=[version(a.model_copy(update={"dau":row["dau"]}),state["budget"],
                              name=row["label"]+" · 게임 수익 가설") for row in scenario(a)["rows"]]
    v=state["options"][1]
    state["selected"]=v
    state["scale"]=max(1,v["rows"][2]["revenue_krw"],v["rows"][2]["cost_krw"])
    state["review"]=dict(before=state["options"][0],final=v,actual=None,rounds=[])
    return state
