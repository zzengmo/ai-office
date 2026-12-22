"""Founder review surface. All revisions use member 03's calculation engine."""
import json
from pathlib import Path
from typing import Annotated, Literal

from fastapi import BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
from pydantic import Field

from backend.finance.loop import Option, score
from backend.finance import games
from backend.shared.contracts import StrictModel

Money = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]


class Terms(StrictModel):
    game: games.Drivers | None = None
    budget: Money | None
    startup: Money | None
    price: Money
    customers: int = Field(strict=True, ge=0, le=1_000_000)
    fixed: Money
    unit: Money
    marketing: Money


class Preview(StrictModel):
    choice: Literal["before", "final"]
    approval_version: int
    terms: Terms


class Classification(StrictModel):
    source_id: str = Field(pattern=r"^[DSTFM][1-9][0-9]*$")
    category: Literal["외부 조사 자료","공식 통계","경쟁사 공개 자료","추가 검증 필요"]
    reason: str = Field(min_length=1,max_length=300)


class Check(StrictModel):
    index: int = Field(ge=0, le=4)
    done: bool


def revise(flow, choice, terms):
    original = flow["review"][choice]["option"]
    costs = original["fixed"]
    old = {k: original[k] for k in ("price","startup","customers","unit")}
    old.update(budget=flow["state"]["budget"], fixed=sum(c["amount_krw"] for c in costs if c["name"]!="marketing"),
               marketing=sum(c["amount_krw"] for c in costs if c["name"]=="marketing"))
    drivers=terms.get("game")
    if flow["review"][choice].get("game"):
        previous=flow["review"][choice]["game"]["inputs"]
        fields=games.Drivers.model_fields
        inputs=games.Assumptions(**(drivers or {k:previous[k] for k in fields}),
              dau=terms["customers"],fixed=terms["fixed"],marketing=terms["marketing"],unit=terms["unit"])
        result=games.version(inputs,terms["budget"],terms["startup"])
        changed=[k for k in old if k!="price" and terms[k]!=old[k]]
        changed.extend(k for k in fields if getattr(inputs,k)!=previous[k])
        result.update(changed=changed,original=old,budget=terms["budget"])
        return result
    changed = [k for k in old if terms[k] != old[k]]
    option = dict(original, **{k:terms[k] for k in ("price","startup","customers","unit")})
    fixed = ([dict(name="기타 월 고정비",amount_krw=terms["fixed"])] if "fixed" in changed
             else [c for c in costs if c["name"]!="marketing"])
    option["fixed"] = fixed + [dict(name="marketing", amount_krw=terms["marketing"])]
    if changed:
        labels = dict(budget="자본",startup="초기비",price="가격",customers="고객 수",fixed="고정비",unit="변동비",marketing="홍보비")
        option.update(name="직접 조정안", basis="사용자 변경 · " + ", ".join(labels[k] for k in changed)
                      + " / 그 외는 기존 가정. 변경 후 수요 및 비용 재검증 필요.",
                      action="조정한 단가와 고객 수로 유료 구매 의사를 다시 확인한다.",
                      tradeoff="수요와 원가는 독립적으로 고정한 가정이며 실제 견적과 결제율 확인 필요")
    result = score(Option.model_validate(option),terms["budget"],flow["state"]["scale"])
    result.update(changed=changed, original=old, budget=terms["budget"])
    return result


def install(app, database, repo, runner, status, live):
    def mode_guard(project_id):
        with database.connection() as db:
            row = db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='mode'",(project_id,)).fetchone()
        if row and json.loads(row[0]) != ("LIVE" if live else "DEMO"):
            raise HTTPException(409, "프로젝트 생성 당시의 LIVE / DEMO 모드로 서버를 시작해 주세요.")

    @app.get("/projects/{project_id}/desk")
    def desk(project_id: str):
        status(project_id)
        return FileResponse(Path(__file__).with_name("desk.html"),headers={"Cache-Control":"no-store",
            "Content-Security-Policy":"default-src 'none'; connect-src 'self'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"})

    @app.get("/projects/{project_id}/evidence")
    def evidence(project_id: str):
        state=status(project_id)
        delivery = None
        if state["status"]=="completed":
            delivery = app.state.load_delivery(project_id)
            state=status(project_id)
        with database.connection() as db:
            notes={r[0]:json.loads(r[1]) for r in db.execute(
                "SELECT kind,payload FROM office_notes WHERE project_id=? AND kind!='delivery_request'", (project_id,))}
        if delivery:
            notes["development"] = delivery
        results={t["task_key"]:repo.get_result(project_id,t["task_key"]) for t in state["tasks"] if t["status"]=="completed"}
        project=repo.get_project(project_id)
        from backend.commerce.store import is_apparel
        from backend.shared.topics import game_request
        notes["commerce"]=bool(state["development"].get("commerce")) or (state["status"]=="completed" and (
            (delivery or {}).get("kind")=="apparel" or is_apparel(project["selected_idea"] or project["prompt"])))
        if project.get("selected_idea") and game_request(project["selected_idea"]):
            notes["game_example"]=games.scenario(games.defaults(project["selected_idea"]))
        return dict(state=state, notes=notes, project=project, results=results,
                    usage=repo.usage(project_id), events=repo.list_events(project_id,limit=10000), flow=repo.finance_review(project_id))

    @app.post("/projects/{project_id}/finance/game")
    def game_scenario(project_id:str, inputs:games.Assumptions):
        status(project_id)
        return games.scenario(inputs)

    @app.post("/projects/{project_id}/finance/preview")
    def preview(project_id:str, request:Preview):
        flow=repo.finance_review(project_id)
        if not flow or flow["approval_version"]!=request.approval_version or not flow["approval_required"]:
            raise HTTPException(409,"승인 상태가 변경됐습니다. 새로고침해 주세요.")
        return revise(flow,request.choice,request.terms.model_dump())

    @app.post("/projects/{project_id}/classification")
    def classify(project_id:str, request:Classification):
        with database.transaction() as db:
            source = None
            for row in db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind IN ('discover','research','strategy','finance','marketing')",(project_id,)):
                source = json.loads(row[0])["sources"].get(request.source_id)
                if source:
                    break
            if not source or not request.reason.strip():
                raise HTTPException(422,"수집된 자료와 분류 근거를 확인하세요.")
            db.execute("INSERT OR REPLACE INTO office_notes VALUES (?,?,?)",
                       (project_id,"type:"+source["url"],request.model_dump_json()))
        return request

    @app.post("/projects/{project_id}/checklist")
    def checklist(project_id:str, request:Check):
        with database.transaction() as db:
            if not db.execute("SELECT 1 FROM projects WHERE project_id=? AND status='completed'",(project_id,)).fetchone():
                raise HTTPException(409,"보고서 확정 후 기록할 수 있습니다.")
            db.execute("INSERT OR REPLACE INTO office_notes VALUES (?,?,?)",
                       (project_id,f"done{request.index}",json.dumps(request.done)))
        return request

    @app.post("/projects/{project_id}/retry")
    def retry(project_id:str, background_tasks: BackgroundTasks):
        mode_guard(project_id)
        with database.transaction() as db:
            if not db.execute("UPDATE projects SET status='queued' WHERE project_id=? AND status='failed'",(project_id,)).rowcount:
                raise HTTPException(409,"실패 상태에서만 다시 실행할 수 있습니다.")
            db.execute("DELETE FROM office_notes WHERE project_id=? AND kind='build' AND json_extract(payload,'$.status')='failed'",(project_id,))
            db.execute("""UPDATE tasks SET status='queued', error=NULL, message='재시도 대기', started_at=NULL,
                       finished_at=NULL WHERE project_id=? AND status IN ('failed','skipped')""",(project_id,))
        background_tasks.add_task(runner.run_project,project_id)
        return {"project_id":project_id, "status":"queued"}

    return mode_guard
