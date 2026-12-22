"""Daily operating checks and the project's next actionable work."""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import logging

from fastapi import HTTPException, Request, Response

from backend.commerce import store
from backend.development.runtime import build_state, current


LOG = logging.getLogger(__name__)
KST = timezone(timedelta(hours=9))
LOW_STOCK = 2
TASKS = dict(discover="아이디어 탐색", research="시장 조사", strategy="사업 전략",
             finance="재무 분석", marketing="마케팅 계획", report="사업계획서")


def order_counts(db, pid):
    pending = db.execute("""SELECT
          SUM(CASE WHEN state='received' THEN 1 ELSE 0 END) AS awaiting_confirmation,
          SUM(CASE WHEN state='confirmed' THEN 1 ELSE 0 END) AS awaiting_shipment,
          SUM(CASE WHEN state='shipped' THEN 1 ELSE 0 END) AS in_transit
          FROM shop_orders WHERE shop_id=?""", (pid,)).fetchone()
    stock = db.execute("""SELECT
          SUM(CASE WHEN v.stock BETWEEN 1 AND ? THEN 1 ELSE 0 END) AS low_stock,
          SUM(CASE WHEN v.stock=0 THEN 1 ELSE 0 END) AS sold_out
          FROM shop_variants v JOIN shop_products p ON p.id=v.product_id
          WHERE p.shop_id=? AND p.state='active' AND v.enabled=1""", (LOW_STOCK,pid)).fetchone()
    return {key:value or 0 for row in (pending,stock) for key,value in dict(row).items()}


def provision_existing(db, pid, project, delivery):
    if db.execute("SELECT 1 FROM shops WHERE id=?",(pid,)).fetchone():
        return True
    topic = project["selected_idea"] or project["prompt"]
    if project["status"]=="completed" and (delivery.get("kind")=="apparel" or store.is_apparel(topic)):
        store.ensure(db,pid,delivery,preserve_catalog=True)
        return True
    return False


def check_day(database, pid, clock=None):
    at = clock or datetime.now(KST)
    day = at.astimezone(KST).date().isoformat()
    with database.transaction() as db:
        if db.execute("SELECT 1 FROM office_daily_checks WHERE project_id=? AND day=?",(pid,day)).fetchone():
            return False
        project=db.execute("SELECT * FROM projects WHERE project_id=?",(pid,)).fetchone()
        if not project or not provision_existing(db,pid,project,current(db,pid)):
            return False
        db.execute("INSERT INTO office_daily_checks VALUES (?,?,?,?)",
                   (pid,day,at.astimezone(KST).isoformat(timespec="seconds"),json.dumps(order_counts(db,pid))))
        return True


def check_shops(database):
    with database.connection() as db:
        ids=[row[0] for row in db.execute("SELECT id FROM shops")]
    for pid in ids:
        check_day(database,pid)


async def monitor(database, stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(check_shops,database)
        except Exception:
            LOG.exception("Local shop checks failed")
        try:
            await asyncio.wait_for(stop.wait(),timeout=45)
        except TimeoutError:
            continue


def view(database, pid, state, clock=None):
    at = clock or datetime.now(KST)
    day = at.astimezone(KST).date().isoformat()
    with database.connection() as db:
        shop = db.execute("SELECT name FROM shops WHERE id=?",(pid,)).fetchone()
        project = db.execute("SELECT selected_idea,prompt FROM projects WHERE project_id=?",(pid,)).fetchone()
        delivery = build_state(db,pid)
        ready = current(db,pid)
        snapshot = db.execute("SELECT checked_at,snapshot FROM office_daily_checks WHERE project_id=? AND day=?",
                              (pid,day)).fetchone()
        counts = order_counts(db,pid) if shop else {}
        watch = db.execute("""SELECT p.name,v.color,v.size,v.stock FROM shop_variants v
                              JOIN shop_products p ON p.id=v.product_id
                              WHERE p.shop_id=? AND p.state='active' AND v.enabled=1 AND v.stock<=?
                              ORDER BY v.stock,p.name,v.color,v.size LIMIT 8""",(pid,LOW_STOCK)).fetchall() if shop else []
    tasks=[]
    def add(kind,title,detail,target,access=""):
        tasks.append(dict(kind=kind,title=title,detail=detail,target=target,access=access))
    if state["status"]=="failed":
        task=next((x for x in state["tasks"] if x["status"]=="failed"),{})
        title=TASKS.get(task.get("task_key"),"사업 분석")
        add("resume","중단된 "+title+" 이어가기",
            task.get("error") or "저장된 업무 결과부터 이어갑니다.","retry_workflow",
            "이 단계에서 LIVE 모델이 다시 호출될 수 있습니다." if state["project_mode"]=="LIVE" else "")
    elif delivery.get("status")=="failed" and state["status"]=="completed":
        add("resume","중단된 웹 제작 이어가기",delivery.get("error") or delivery.get("label") or "검수 전 제작을 다시 실행합니다.",
            "retry_build","LIVE 모델이 다시 호출될 수 있습니다." if state["project_mode"]=="LIVE" else "")
    if state["status"]=="awaiting_confirmation":
        add("approval","아이디어 확정","다음 업무를 시작할 사업 주제를 선택하세요.","discover")
    if state["status"]=="awaiting_finance_approval":
        add("approval","재무안 검토","재무 조건을 승인하면 다음 업무를 이어갑니다.","finance")
    if counts.get("awaiting_confirmation"):
        add("orders",f"새 주문 {counts['awaiting_confirmation']}건 확인","고객의 주문 요청을 확인하세요.","orders")
    if counts.get("awaiting_shipment"):
        add("shipment",f"발송 대기 {counts['awaiting_shipment']}건","확정한 주문의 발송을 준비하세요.","orders")
    if counts.get("low_stock") or counts.get("sold_out"):
        add("stock","재고 점검",f"재고 {LOW_STOCK}개 이하 {counts['low_stock']}개 옵션 · 품절 {counts['sold_out']}개 옵션","stock")
    active = [TASKS.get(t["task_key"],t["task_key"]) for t in state["tasks"] if t["status"]=="running"]
    if delivery.get("status") in ("queued","running"):
        active.append(delivery.get("label","웹 제작 진행 중"))
    return dict(day=day, name=(project[0] or project[1]) if project else "",
                storefront=bool(shop),shop_name=shop[0] if shop else "",
                checked_at=snapshot[0] if snapshot else None,
                checked_counts=json.loads(snapshot[1]) if snapshot else None,counts=counts,
                stock=[dict(row) for row in watch],tasks=tasks,active=active,version=ready.get("version",0),
                project_status=state["status"],build_status=delivery.get("status",""),
                build_step=delivery.get("step",0))


def install(app,database,status):
    path="/projects/{project_id}/agenda"

    @app.get(path)
    def agenda(project_id:str,response:Response):
        response.headers["Cache-Control"]="no-store"
        return view(database,project_id,status(project_id))

    @app.post(path)
    def check(project_id:str,request:Request,response:Response):
        if (request.headers.get("x-office-action")!="agenda"
                or request.headers.get("sec-fetch-site","same-origin")!="same-origin"):
            raise HTTPException(403,"AI OFFICE의 오늘 할 일에서 점검하세요.")
        current_state=status(project_id)
        check_day(database,project_id)
        response.headers["Cache-Control"]="no-store"
        return view(database,project_id,current_state)
