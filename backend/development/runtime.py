"""Versioned, local-only prototype builds. No model output is executed as code."""
import hashlib
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import HTTPException
from fastapi.responses import FileResponse
from pydantic import Field

from backend.shared.contracts import StrictModel
from . import build, render
from .games import SUPPORTED, classify, rules_for, describe
from backend.shared.topics import game_request

LOCK = threading.Lock()
TYPES = {
 "dodge": ("비행 시작", ["좌우 이동", "소행성 회피", "생존 점수"]),
 "bakery": ("장사 시작", ["주문 확인", "반죽과 속 채우기", "뒤집고 판매하기"]),
 "collection": ("무료 뽑기", ["별 조각 뽑기", "수집 도감", "중복 기록"]),
 "interview": ("면접 연습 시작", ["면접 질문","답변 점검","연습 기록"]),
 "shop": ("상품 둘러보기", ["상품 상세","장바구니","모의 주문"]),
 "cafe": ("메뉴 보기", ["메뉴","모의 주문","방문 예약"]),
 "booking": ("일정 선택", ["서비스 목록","일정 선택","예약 확인"]),
 "school": ("강의 둘러보기", ["강의 목록","학습 활동","진도 확인"]),
 "estimate": ("견적 계산", ["작업 선택","수량과 단가","견적 비교"]),
 "planner": ("일정 만들기", ["목표 입력","주간 계획","진행률 기록"]),
 "features": ("기능 체험", ["기능 선택","입력 점검","결과 기록"]),
}
PHASES = ["사업 요구사항 분석","핵심 기능 정의","화면 구성 설계","디자인 선택","웹 코드 구성","파일 저장",
          "상호작용 확인","브라우저 렌더링","소스 압축","결과 전달"]


class Revision(StrictModel):
    request: str = Field(min_length=1,max_length=250)
    version: int = Field(ge=1)


def clean(text):
    text=re.sub(r"(?i)(?:sk-|tvly-|bearer\s+|api[_ -]?key\s*[:=]\s*)[\w.-]+|\S+@\S+|\+?\d[\d .-]{7,}\d|https?://\S+", "[비공개]", text)
    return re.sub(r"[가-힣]{2,4}(?:님|씨)|(?:이름|성명|주소|연락처)\s*[:：]\s*\S+","[비공개]",text)


def plan(model, request, old):
    kind=model["kind"]
    title=model["name"]
    topic = model.get("topic", title)
    proposed = model.get("proposed", {})
    game, reason = classify(topic, proposed)
    if game:
        kind = game
    elif re.search(r"카페|커피|식당|음식점|맛집|베이커리|레스토랑", title):
        kind="cafe"
    elif re.search(r"교육|강의|학습|과외|학원|코딩 수업", title):
        kind="school"
    elif re.search(r"쇼핑몰|스토어|상품 판매",title):
        kind="shop"
    elif re.search(r"견적|제작 대행|인쇄|렌탈|주문 제작",title):
        kind="estimate"
    elif re.search(r"루틴|운동|일정 관리|습관|플래너|챌린지",title):
        kind="planner"
    elif re.search(r"AI|SaaS|분석|자동화",title,re.I) and kind=="shop":
        kind="features"
    name=clean(title)
    if reason:
        return dict(kind="unsupported", name=name, message=reason + " " + SUPPORTED)
    action,scope=TYPES[kind]
    brand=name.split()[0][:12] if name.split() else "프로토타입"
    if kind=="interview":
        brand="답변연습실"
    values=dict(theme=old.get("theme","light"),compact=old.get("compact",False),
                search=old.get("search",kind in ("shop","cafe","booking","school")))
    if kind in ("dodge", "bakery"):
        previous = old.get("rules", {}) if old.get("kind") == kind else {}
        try:
            rules = rules_for(kind, topic, proposed, previous, request)
        except ValueError as exc:
            if request:
                raise HTTPException(422, str(exc)) from exc
            return dict(kind="unsupported", name=name, message=str(exc) + " " + SUPPORTED)
        values["rules"] = rules
        scope = describe(kind, rules)
    elif kind == "collection" and request:
        raise HTTPException(422, "무료 수집 도감은 현재 규칙 수정을 지원하지 않습니다.")
    elif request:
        if re.search("밝|라이트|흰색",request):
            values["theme"]="light"
        elif re.search("어둡|어두|다크|검정",request):
            values["theme"]="dark"
        elif "모바일" in request or "간결" in request:
            values["compact"]=True
        elif "넓게" in request:
            values["compact"]=False
        elif "검색" in request and kind in ("shop","cafe","booking","school"):
            values["search"]=not bool(re.search("제거|삭제|빼|숨",request))
        elif not re.search("가격|재무|동기화|다시 제작",request):
            raise HTTPException(422,"지원하는 요청은 밝게, 다크 모드, 모바일, 넓게, 목록 검색 추가·삭제, 승인 가격 동기화입니다.")
    items=[clean(x) for x in model["features"]]
    if kind=="cafe":
        items=["시그니처 메뉴","오늘의 추천 메뉴","시즌 한정 메뉴"]
    elif kind=="shop":
        items=[brand+" "+x for x in ("기본 상품","체험 상품","추천 상품")]
    elif kind=="school":
        items=[f"{i+1}강 · {f}" for i,f in enumerate(items)]
    return dict(release=3 if game else 2,kind=kind,action=action,scope=scope,brand=brand,name=name,items=items,
                price=model["price"],pitch=clean(model["pitch"]),audience=clean(model["audience"]).split(".")[0][:28],
                features=[clean(x) for x in model["features"]], **values)


def check(path, kind):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        for channel in ("chrome","msedge"):
            try:
                browser=pw.chromium.launch(channel=channel,headless=True)
                break
            except Exception:
                browser=None
        if not browser:
            raise RuntimeError("Chrome 또는 Edge를 확인하세요.")
        page=browser.new_page(viewport={"width":1200,"height":800},offline=True)
        page.set_default_timeout(4000)
        page.goto((path/"index.html").as_uri())
        page.wait_for_selector("#start")
        page.screenshot(path=path/"preview.png")
        for width in (390,1200):
            page.set_viewport_size(dict(width=width,height=800))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.click("#start")
        if kind in ("shop","cafe","booking","school"):
            page.click("#item0")
            page.click("#continue")
            if kind=="school":
                page.click("#complete")
                assert page.locator("progress").evaluate("el=>el.value")>0
            elif kind=="booking":
                page.fill("#alias","체험")
                page.click("#book")
                page.wait_for_selector("#again")
            else:
                page.click("#order")
                page.wait_for_selector("#again")
        elif kind == "bakery":
            pan = page.locator("#pan0")
            pan.click()
            page.locator("#fill0").click()
            pan.click()
            page.locator("#pan0[data-step=flip]").click()
            page.locator("#pan0[data-step=serve]").click()
            assert int(page.locator("#points").inner_text()) == page.evaluate("project.rules.points")
        elif kind == "dodge":
            page.keyboard.down("ArrowRight")
            page.wait_for_function("Number(document.querySelector('#sky').dataset.shipX) > 260")
            page.keyboard.up("ArrowRight")
            page.keyboard.down("ArrowLeft")
            page.wait_for_function("Number(document.querySelector('#sky').dataset.shipX) < 220")
            page.keyboard.up("ArrowLeft")
            page.locator("#sky").click()
            page.wait_for_function("Number(document.querySelector('#points').textContent) > 0")
            page.wait_for_function("lives === rules.lives - 1")
            if page.evaluate("rules.lives === 1"):
                page.wait_for_selector("#sky[data-state=lost]")
                page.click("#start")
                assert page.locator("#points").inner_text() == "0"
            else:
                assert page.locator("#sky").get_attribute("data-state") == "playing"
        elif kind == "collection":
            assert page.locator(".unlocked").count() == 1
            page.click("#start")
            assert page.locator("#draws").inner_text() == "2"
        elif kind == "estimate":
            page.fill("#units", "3")
            page.fill("#rate", "12000")
            page.click("#quote")
            assert "36,000" in page.inner_text("main")
        elif kind == "planner":
            page.fill("#goal", "조깅")
            page.click("#plan")
            page.click("#day0")
            assert page.locator("progress").evaluate("el=>el.value") == 1
        else:
            page.fill("#answer","사용 흐름 3건 점검")
            page.click("#analyze")
            page.click("#dashboard")
            assert "3건" in page.inner_text("main")
        browser.close()


def note(db,pid,key,value):
    db.execute("INSERT OR REPLACE INTO office_notes VALUES(?,?,?)",
               (pid,key,json.dumps(value,ensure_ascii=False)))


def folder(database,pid,version):
    key=hashlib.sha256((database.path.name+":"+pid).encode()).hexdigest()
    return database.path.parent/"prototypes"/key/f"v{int(version)}"


def current(db,pid):
    row=db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='development'",(pid,)).fetchone()
    return json.loads(row[0]) if row else {}


def generate(database,pid,request="",version=None,manual=False):
    with LOCK:
        with database.connection() as db:
            status=db.execute("SELECT status FROM projects WHERE project_id=?",(pid,)).fetchone()
            if not status:
                raise HTTPException(404,"프로젝트를 찾지 못했습니다.")
            if manual and status[0]!="completed":
                raise HTTPException(409,"보고서를 먼저 완성하세요.")
            old=current(db,pid)
            if version is not None and old.get("version")!=version:
                raise HTTPException(409,"변경된 버전을 다시 열어 주세요.")
            raw=build(db,pid)
            model=plan(raw,request,old)
            if old and not request and all(old.get(k)==v for k,v in model.items()) and (
                old.get("status") == "unsupported" or (folder(database,pid,old["version"])/"index.html").exists()
            ):
                return old
            v=db.execute("SELECT COALESCE(MAX(version),0)+1 FROM prototype_versions WHERE project_id=?",(pid,)).fetchone()[0]
        if model["kind"] == "unsupported":
            if request:
                raise HTTPException(422, model["message"])
            result = dict(**model, status="unsupported", verified=False, preview=False)
            with database.transaction() as db:
                note(db,pid,"development",result)
                note(db,pid,"build",dict(step=0, status="unsupported", label="게임 규칙 지원 범위 확인"))
            return result
        path=folder(database,pid,v)
        while path.exists():
            v+=1
            path=folder(database,pid,v)
        def progress(step):
            with database.transaction() as db:
                note(db,pid,"build",dict(step=step,label=PHASES[step-1],status="running"))
        progress(1)
        try:
            progress(2)
            progress(3)
            progress(4)
            html=render(model)
            progress(5)
            path.mkdir(parents=True)
            (path/"index.html").write_text(html,encoding="utf-8")
            progress(6)
            if not html.strip() or "function home(" not in html:
                raise ValueError("웹 체험 시작 화면을 만들 수 없습니다.")
            progress(7)
            progress(8)
            try:
                check(path,model["kind"])
                verified=True
            except Exception as exc:
                if old:
                    raise HTTPException(409,"검수 실패로 직전 버전을 유지했습니다.") from exc
                verified=False
            progress(9)
            with ZipFile(path/"source.zip","w",compression=ZIP_DEFLATED) as archive:
                archive.write(path/"index.html","index.html")
            result=dict(**model, version=v,verified=verified,preview=(path/"preview.png").exists(),
                        created=datetime.now(timezone.utc).isoformat(timespec="seconds"),mode=raw["mode"],
                        request=clean(request) or "승인안 반영", source_ids=raw["source_ids"],
                        path=str(path.relative_to(database.path.parent)), engine="local")
            with database.transaction() as db:
                if manual and db.execute("SELECT status FROM projects WHERE project_id=?",(pid,)).fetchone()[0]!="completed":
                    raise HTTPException(409,"재무안이 변경됐습니다.")
                note(db,pid,"development",result)
                note(db,pid,"build",dict(step=10,label=PHASES[9] if verified else "브라우저 검수 필요",
                                         status="completed" if verified else "unverified"))
                db.execute("INSERT INTO prototype_versions VALUES (?,?,?)",(pid,v,json.dumps(result,ensure_ascii=False)))
            return result
        except Exception:
            with database.transaction() as db:
                note(db,pid,"build",dict(step=0,label="개발 검수 실패",status="failed"))
            raise


def install(app,database):
    def load(pid):
        with database.connection() as db:
            row=db.execute("SELECT status FROM projects WHERE project_id=?",(pid,)).fetchone()
            if not row:
                raise HTTPException(404,"프로젝트를 찾지 못했습니다.")
            if row[0]!="completed":
                raise HTTPException(409,"사업계획서 확정 후 열 수 있습니다.")
            result=current(db,pid)
        if result.get("status") == "unsupported":
            return result
        legacy_game = result.get("release", 1) < 3 and game_request(result.get("name", ""))
        if not result or legacy_game or not (folder(database,pid,result["version"])/"index.html").exists():
            return generate(database,pid,manual=True)
        return result

    @app.get("/projects/{project_id}/development")
    def development(project_id:str):
        result=load(project_id)
        with database.connection() as db:
            result["history"]=[dict(version=r[0],request=r[1]) for r in db.execute(
                "SELECT version,json_extract(payload,'$.request') FROM prototype_versions WHERE project_id=? ORDER BY version DESC",(project_id,))]
        return result

    @app.post("/projects/{project_id}/development/revise")
    def revise(project_id:str,body:Revision):
        if not body.request.strip():
            raise HTTPException(422, "변경할 내용을 입력하세요.")
        return generate(database,project_id,body.request.strip(),body.version,True)

    @app.get("/projects/{project_id}/prototype")
    def prototype(project_id:str,version:int|None=None):
        info=load(project_id)
        if info.get("status") == "unsupported" and version is None:
            raise HTTPException(422, info["message"])
        v=version if version is not None else info["version"]
        with database.connection() as db:
            if not db.execute("SELECT 1 FROM prototype_versions WHERE project_id=? AND version=?",(project_id,v)).fetchone():
                raise HTTPException(404,"저장된 버전이 없습니다.")
        return FileResponse(folder(database,project_id,v)/"index.html",headers={"Cache-Control":"no-store",
            "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"})

    @app.get("/projects/{project_id}/development/preview")
    def preview(project_id:str):
        info=load(project_id)
        if not info["preview"]:
            raise HTTPException(404,"미리보기를 생성하지 못했습니다.")
        return FileResponse(folder(database,project_id,info["version"])/"preview.png",headers={"Cache-Control":"no-store"})

    @app.get("/projects/{project_id}/development/source")
    def source(project_id:str):
        info=load(project_id)
        if info.get("status") == "unsupported":
            raise HTTPException(422, info["message"])
        return FileResponse(folder(database,project_id,info["version"])/"source.zip",
                            filename=f"prototype-v{info['version']}.zip")
