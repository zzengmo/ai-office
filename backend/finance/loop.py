"""Compare plans using the same demand shocks and scoring scale in each round."""
from typing import Literal
from statistics import median
from pydantic import Field
from ..strategy.business import Record, Text, Count, Pricing
from .assumptions import Finance, FixedCost
from .calculation import calculate
from .validation import verify

RATES = (30, 60, 100, 150)


class Option(Record):
    name: Text
    action: Text
    price: Count
    customers: Count
    startup: Count | None
    fixed: list[FixedCost]
    unit: Count
    market: int = Field(ge=1, le=5)
    growth: int = Field(ge=1, le=5)
    basis: Text
    tradeoff: Text


class Alternatives(Record):
    options: list[Option] = Field(min_length=3,max_length=3)


class Review(Record):
    concern: Text
    request: Text
    decision: Literal["revise","hold"]


class Revision(Record):
    proposal: Option
    reason: Text


class Actual(Record):
    month: Text
    customers: Count
    sales: Count
    fixed: Count
    variable: Count
    note: str = ""


def simulate(o):
    costs = Finance(fixed_costs=o.fixed, variable_cost_per_customer_krw=o.unit,
                    assumptions=[o.basis],limitations=[o.tradeoff])
    rows = []
    for rate in RATES:
        n = o.customers * rate // 100
        price = Pricing(price_krw=o.price, monthly_customers=n,basis=o.basis)
        result = calculate(price,costs)
        row = dict(rate=rate, **price.model_dump(), **costs.model_dump(), **result)
        verify(row)
        rows.append(row)
    return rows


def score(o,budget,scale):
    rows = simulate(o)
    base = rows[2]
    profit = base["profit_krw"]
    be = base["break_even_customers"]
    short = None if budget is None or o.startup is None else max(0,o.startup-budget)
    # Fixed denominator across all plans. Unverified capital fit gets half its weight.
    parts = [15+15*profit/(abs(profit)+scale),
             sum(6.25 for r in rows if r["profit_krw"]>=0),
             0 if be is None else 15*o.customers/max(1,o.customers+be),
             7.5 if short is None else 15 if not short else 0,
             2*o.market,o.growth]
    flags=[]
    if not base["revenue_krw"] and not base["cost_krw"]:
        parts=[0]*len(parts)
        flags.append("매출·비용 미산정 · 수익성 평가 보류")
    elif not base["cost_krw"] and o.startup is None:
        flags.append("운영비 확인 전 · 수익성 평가 보류")
        parts[0]=parts[1]=0
    if short is None: flags.append("초기비 또는 자금 미확인")
    elif short: flags.append(f"초기 자금 {short:,}원 부족")
    if be is None: flags.append("고객당 이익이 0원 이하")
    if not o.customers: flags.append("유료 고객 0명")
    if rows[0]["profit_krw"]<0: flags.append("고객 30% 시 적자")
    if profit<0: flags.append("기본안 적자")
    return dict(option=o.model_dump(),rows=rows,score=round(sum(parts),2),parts=parts,
                gap=short,flags=flags,eligible=base["cost_krw"]>0 and short==0 and be is not None and profit>=0 and o.customers>0)


def rank(x):
    return (x["eligible"],bool(x["rows"][2]["cost_krw"]),x["gap"]==0,x["gap"] is None,x["score"],x["rows"][0]["profit_krw"])


def better(old,new):
    return (rank(new)>rank(old) and
            all(new["rows"][i]["profit_krw"]>=old["rows"][i]["profit_krw"] for i in (0,1,2))
            and any(new["rows"][i]["profit_krw"]>old["rows"][i]["profit_krw"] for i in (0,1,2)))


def error_record(version,actual):
    p=version["rows"][2]
    observed=dict(customers=actual.customers,sales=actual.sales,fixed=actual.fixed,
                  variable=actual.variable,profit=actual.sales-actual.fixed-actual.variable)
    predicted=dict(customers=p["monthly_customers"],sales=p["revenue_krw"],
                   fixed=sum(x["amount_krw"] for x in p["fixed_costs"]),
                   variable=p["variable_cost_per_customer_krw"]*p["monthly_customers"],profit=p["profit_krw"])
    delta={k:observed[k]-v for k,v in predicted.items()}
    drivers={"매출 부족":-delta["sales"],"고정비 초과":delta["fixed"],"변동비 초과":delta["variable"]}
    lessons=[f"{k} {v:,}원" for k,v in drivers.items() if v>0]
    return dict(month=actual.month,actual=observed,expected=predicted,delta=delta,
                note=actual.note,drivers=lessons or ["예상 대비 매출과 비용 악화 없음"])


def recalibrate(original,history):
    # Only the current project's latest three actual months, never synthetic scenarios.
    recent=[x["actual"] for x in history[-3:]]
    n=int(median(x["customers"] for x in recent))
    fixed=int(median(x["fixed"] for x in recent))
    paid=[x for x in recent if x["customers"]]
    unit=round(sum(x["variable"] for x in paid)/sum(x["customers"] for x in paid)) if paid else original.unit
    price=round(sum(x["sales"] for x in paid)/sum(x["customers"] for x in paid)) if paid else original.price
    fixed+=round(sum(x["variable"] for x in recent if not x["customers"])/len(recent))
    return Option(**{**original.model_dump(),"name":"실적 반영 기준안","customers":n,"price":price,
        "fixed":[{"name":"실적 고정비 및 미배분 비용","amount_krw":fixed}],"unit":unit,
        "basis":f"최근 {len(recent)}개월 고객 수·고정비 중앙값과 고객당 매출·변동비 사용. 고객 0명인 달의 변동비는 미배분 비용에 포함.",
        "action":"실제 지출 내역을 검토하고 신규 비용 약정은 보류한다.",
        "tradeoff":"과거 실적을 바탕으로 한 추정. 홍보비 세부 내역은 별도 확인 필요."})


def export_pair(strategy,version):
    from ..strategy.business import Strategy
    o=version["option"]
    row=version["rows"][2]
    data=Strategy.model_validate(strategy["data"]).model_dump()
    data["pricing_assumptions"]={k:row[k] for k in ("price_krw","monthly_customers","basis")}
    data["revenue_model"]=f"{o['name']} · {o['action']} · 월 고객당 {o['price']:,}원"
    if version.get("game"):
        data["revenue_model"]=f"광고 및 선택형 아이템 · DAU 1명당 월 환산 {o['price']:,}원 · 검증 전 가설"
    data["limitations"] += [o["tradeoff"]]+version["flags"]
    data["risks"].append(dict(risk=o["tradeoff"],mitigation=o["action"]))
    f={k:v for k,v in row.items() if k not in ("rate","basis")}
    f.update(period="monthly",currency="KRW")
    if not any(x["name"]=="marketing" for x in f["fixed_costs"]):
        f["fixed_costs"]=f["fixed_costs"]+[dict(name="marketing",amount_krw=0)]
    f["limitations"]=f["limitations"]+version["flags"]
    return dict(strategy=dict(summary=data["revenue_model"],data=data),
                finance=dict(summary=f"월 예상 손익 {f['profit_krw']:,}원",data=f))
