"""Adapters for the shared workflow. Demo analysis is offline. Separate paid lookup requires explicit consent."""
import json
from contextlib import closing
from dataclasses import asdict
from langchain_core.callbacks import BaseCallbackHandler
from AI_Jaemoo import demo,feedback
from . import finance, strategy, marketing, report
from .strategy.feedback import caller, start
from . import office_demo, news, evidence
from .shared.contracts import StageExecution, UsageRecord, validate_agent_output
from .shared.usage import estimate_cost_usd

class Meter(BaseCallbackHandler):
    def __init__(self, model):
        self.model=model
        self.records=[]
    def on_llm_end(self,response,**kw):
        msg=response.generations[0][0].message
        meta=msg.usage_metadata or {}
        a,b=meta.get("input_tokens"),meta.get("output_tokens")
        self.records.append(UsageRecord(self.model,"completed",a,b,estimate_cost_usd(self.model,a,b)))

def local(x):
    ctx=asdict(x)
    ctx.pop("task_key")
    ctx["input"].pop("selected_candidate_id",None)
    prev=ctx["previous_results"]
    if "strategy" in prev:
        data=prev["strategy"]["data"]
        prices=data["pricing_assumptions"]
        if len(prices)!=1:
            raise ValueError("승인할 가격 정책 한 개가 필요합니다.")
        data["pricing_assumptions"]=prices[0]
    if x.task_key=="report":
        ctx.update(model_id=None,reasoning_effort=None)
    return ctx

def pack(key,v,offline):
    if key=="strategy":
        v["data"]["pricing_assumptions"]=[v["data"]["pricing_assumptions"]]
    if offline:
        v["summary"]="[DEMO] "+v["summary"]
        v["data"]["limitations"].append(office_demo.NOTICE)
    return validate_agent_output(key,v)

def handlers(offline,db):
    if offline:
        discover=office_demo.discover
        def research(x):
            return pack("research",office_demo.research(x),True)
    else:
        from .research.agent import ResearchAgent
        agent=ResearchAgent.from_env()
        def discover(x):
            return evidence.investigate(agent,x,news.read(db,x.project_id))
        def research(x):
            return evidence.investigate(agent,x)

    def execute(x):
        ctx=local(x)
        k=x.task_key
        meter=Meter(x.model_id)
        if k=="strategy":
            if offline:
                v=office_demo.strategy(ctx)
            else:
                v=strategy.run(ctx,callbacks=[meter],search_mode="grounded")
        elif k=="finance":
            v=finance.run(ctx,model=demo.ExampleModel(tool_name="Finance",answer=demo.sample()["finance"]),search_mode="off") if offline else finance.run(ctx,callbacks=[meter],search_mode="grounded")
            base=ctx["previous_results"]["strategy"]
            with db.connection() as con:
                opt=con.execute("SELECT model_id,reasoning_effort FROM model_settings WHERE project_id=? AND role='strategy'",(x.project_id,)).fetchone()
            sc={**ctx,**dict(opt)}
            sm=Meter(sc["model_id"])
            def call(role,*args):
                return caller(sc if role=="strategy" else ctx,[sm if role=="strategy" else meter])(role,*args)
            s=start(ctx,base,v,offline,call)
            s["initial_cost_notes"]=v["data"]["assumptions"]
            s["sources"]=ctx["previous_results"]["research"]["data"]["sources"]
            s.update(id=x.project_id,version=1,pending=True,strategy_model=sc["model_id"],strategy_effort=sc["reasoning_effort"])
            with db.transaction() as con:
                con.execute("INSERT INTO sessions VALUES(?,?,?)",(x.project_id,1,feedback.encode(s)))
                con.execute("INSERT INTO records(id,version,kind,body) VALUES(?,?,?,?)",(x.project_id,1,"demo" if offline else "live",feedback.encode(s["review"])))
                for row in sm.records:
                    con.execute("INSERT INTO usage_logs(task_id,model_id,status,input_tokens,output_tokens,estimated_cost_usd) SELECT task_id,?,?,?,?,? FROM tasks WHERE project_id=? AND task_key='strategy'",(*asdict(row).values(),x.project_id))
        elif k=="marketing":
            if offline:
                req=marketing.Request.model_validate(ctx)
                draft=office_demo.marketing(req)
                v=marketing.finalize(req,marketing.Proposal.model_validate(draft))
            else:
                v=marketing.run(ctx,config={"callbacks":[meter]})
                v["data"]["limitations"].append("채널별 배정과 KPI는 제안입니다. 실제 성과나 노출 단가를 보장하지 않습니다.")
        else:
            v=report.run(ctx)
            evidence.append_report(v,ctx,news.read(db,x.project_id))
            if offline:v["data"]["markdown"]="> DEMO · 가상 사례입니다.\n\n"+v["data"]["markdown"]
        return StageExecution(pack(k,v,offline),tuple(meter.records))
    return dict(discover=discover,research=research,strategy=execute,finance=execute,marketing=execute,report=execute)

def attach(app,offline):
    from fastapi import HTTPException, BackgroundTasks, Header
    from fastapi.responses import HTMLResponse
    from uuid import UUID
    from .shared.workflow.runner import utc_now,_insert_event
    db=app.state.database
    runner=app.state.runner
    with closing(feedback.connect(db.path)):pass
    runner.handlers=handlers(offline,db)
    runner.approval_required=True
    app.state.mode="demo" if offline else "live"
    def pending(key):
        with db.connection() as con:
            return bool(con.execute("""SELECT 1 FROM sessions s JOIN tasks t ON s.id=t.project_id
              WHERE s.id=? AND s.version=1 AND t.task_key='finance' AND t.status='completed'""",(key,)).fetchone())
    app.state.pending=pending

    @app.get("/review/{project_id}",response_class=HTMLResponse)
    def review_page(project_id:UUID):
        key=str(project_id)
        from pathlib import Path
        html=(Path(__file__).parent/"ui"/"review.html").read_text(encoding="utf8")
        html=html.replace("__TOKEN__",feedback.TOKEN)
        return HTMLResponse(html,headers={"Cache-Control":"no-store","X-Frame-Options":"DENY"})

    @app.post("/review/{project_id}/api")
    def review_request(project_id:UUID, body:dict, background_tasks:BackgroundTasks,x_session:str=Header("")):
        key=str(project_id)
        op=body.get("op")
        if x_session!=feedback.TOKEN or op not in ("get","approve","actual"):
            raise HTTPException(403,"허용되지 않은 요청")
        first=op=="approve" and body.get("version")==1
        def commit(con,s,operation):
            if not first:return
            pair=feedback.export_pair(s["base"],s["approved"])
            now=utc_now()
            for k,v in pair.items():
                if k=="finance":
                    evidence.label_finance(v["data"],s.get("facts",[]),s.get("sources",[]))
                    if not offline:
                        for line in s.get("initial_cost_notes",[]):
                            if "[S" in line and line not in v["data"]["assumptions"]:
                                v["data"]["assumptions"].append("초기 조사 참고 · 승인 금액과 다를 수 있음 · "+line)
                result=pack(k,v,offline)
                row=con.execute("SELECT task_id FROM tasks WHERE project_id=? AND task_key=? AND status='completed'",(key,k)).fetchone()
                if not row:raise ValueError("분석 완료 후 승인하세요.")
                con.execute("UPDATE results SET summary=?,data_json=? WHERE task_id=?",(result.summary,json.dumps(result.data,ensure_ascii=False),row[0]))
            _insert_event(con,project_id=key,event_type="result_saved",task_id=row[0],message="전략과 재무 계획 승인 완료",created_at=now)
        if first and not pending(key):
            from fastapi.responses import JSONResponse
            return JSONResponse({"error":"분석 중이거나 이미 승인한 프로젝트입니다."},status_code=409)
        if not feedback.lock.acquire(False):raise HTTPException(409,"다른 검토가 진행 중입니다.")
        try:
            s=feedback.run({**body,"id":key},path=db.path,on_save=commit)
        except Exception as e:
            from fastapi.responses import JSONResponse
            msg=str(e) if type(e)==ValueError and len(str(e))<100 else "프로젝트, 실적 입력 또는 모델 설정을 확인하세요."
            return JSONResponse({"error":msg},status_code=409)
        finally:feedback.lock.release()
        if first:background_tasks.add_task(runner.run_project,key)
        return s


    from threading import Lock
    search_lock=Lock()

    def read_session(con,key):
        row=con.execute("SELECT state FROM sessions WHERE id=?",(key,)).fetchone()
        if not row:raise HTTPException(404,"재무 검토를 먼저 시작하세요.")
        return json.loads(row[0])

    @app.get("/projects/{project_id}/cost-sources")
    def cost_sources(project_id:UUID):
        with db.connection() as con:
            return read_session(con,str(project_id)).get("extra_costs",{})

    @app.post("/review/{project_id}/cost-search")
    def cost_search(project_id:UUID,body:dict,x_session:str=Header("")):
        from .config import load_api_keys
        from .research.agent import ResearchAgent
        from types import SimpleNamespace
        key=str(project_id)
        if x_session!=feedback.TOKEN or body.get("confirm_paid") is not True:
            raise HTTPException(403,"유료 검색 동의가 필요합니다.")
        if not search_lock.acquire(False):raise HTTPException(409,"추가 검색이 진행 중입니다.")
        try:
            with db.connection() as con:
                state=read_session(con,key)
            topic=state["idea"]
            queries=evidence.plan({"selected_idea":topic})[1:]
            load_api_keys()
            try:
                agent=ResearchAgent.from_env()
            except (ValueError,RuntimeError):
                raise HTTPException(503,".env에서 OpenAI와 Tavily 키를 확인하세요.") from None
            notes=[]
            try:
                results=evidence.collect(agent,SimpleNamespace(model_id="gpt-4o-mini",reasoning_effort=None),
                    queries,topic+" 비용 단가",[],notes)
            except Exception:
                raise HTTPException(502,"검색 또는 원문 검토 요청에 실패했습니다. API 설정과 잔액을 확인하세요.") from None
            results=[r for r in results if r["kind"] in ("고정비","변동비","광고비")]
            if not results:
                return {"message":" ".join(notes) or "2개 검색어로 조사했지만 조건과 금액을 대조할 수 있는 근거가 없습니다. 기존 자료를 유지합니다."}
            with feedback.lock, db.transaction() as con:
                state=read_session(con,key)
                old=state.get("extra_costs",{})
                saved=old.get("items",[])
                by_claim={item["statement"]:item for item in saved+results}
                items=list(by_claim.values())[-24:]
                sources,findings=evidence.format_facts(items,"C")
                dates={s["url"]:s["retrieved_at"] for s in old.get("sources",[])}
                fresh={s["url"] for r in results for s in r["sources"]}
                for s in sources:
                    if s["url"] not in fresh:s["retrieved_at"]=dates.get(s["url"],s["retrieved_at"])
                state["extra_costs"]=dict(items=items,sources=sources,market_findings=findings)
                con.execute("UPDATE sessions SET state=? WHERE id=?",(feedback.encode(state),key))
            return {"message":f"원문과 대조한 항목 {len(results)}건을 반영했습니다. 계산 금액은 그대로입니다."}
        finally:
            search_lock.release()
