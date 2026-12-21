"""Separate search evidence, user assumptions and recorded campaign data."""
import json
import re
from fastapi import HTTPException
from pydantic import Field
from backend.shared.contracts import StrictModel
from backend.strategy.search import collect, tavily
from backend import trace


def investigate(agent_input, data, search=tavily):
    research=agent_input.previous_results["research"]["data"]
    sources=research.get("sources",[])
    idea=str(agent_input.input.get("selected_idea") or "")[:60]
    rivals=[r["name"] for r in research.get("competitors",[])][:2]
    jobs=[]
    groups=[]
    if rivals:
        jobs.append(("경쟁사 홍보",r"광고|홍보|캠페인|마케팅|프로모션",rivals,
                     " ".join(rivals)+" 마케팅 캠페인 홍보 사례"))
    for channel in data["channels"][:3]:
        name=channel["name"][:45]
        jobs.append((name+" 광고 단가",r"CPC|CPM|클릭당|광고비|광고 단가",[name],
                     name+" 광고 비용 CPC CPM 공식 한국 "+idea[:30]))
    pending=[]
    for title,pattern,names,query in jobs:
        ids=[]
        for s in sources:
            text=s["title"]+" "+s["evidence"]
            if re.search(pattern,text,re.I) and any(n in text for n in names):
                ids.append(s["source_id"])
        if not ids:
            pending.append((title,query))
        groups.append({"title":title,"ids":ids[:3]})
    refs,notes=collect(pending,search,"auto","M","마케팅")
    for g in groups:
        g["ids"].extend(r["id"] for r in refs if r["category"]==g["title"])
    trace.note(ad_research=groups,ad_notes=notes)


class Performance(StrictModel):
    new_customers: int|None=Field(default=None,ge=0,le=1000000,strict=True)
    months: int|None=Field(default=None,ge=1,le=600,strict=True)
    actual_spend: int|None=Field(default=None,ge=0,le=10**12,strict=True)
    actual_customers: int|None=Field(default=None,ge=0,le=1000000,strict=True)
    actual_revenue: int|None=Field(default=None,ge=0,le=10**12,strict=True)


def install(app,database):
    @app.post("/projects/{project_id}/marketing/performance")
    def save_performance(project_id:str,body:Performance):
        with database.transaction() as db:
            if not db.execute("SELECT 1 FROM projects WHERE project_id=? AND status='completed'",(project_id,)).fetchone():
                raise HTTPException(409,"완료된 프로젝트에서 입력해 주세요.")
            db.execute("INSERT OR REPLACE INTO office_notes VALUES (?, 'performance', ?)",(project_id,body.model_dump_json()))
        return body
