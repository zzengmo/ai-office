"""Build and browser-test versioned sites. Public release is a separate action."""
import hashlib
import json
import re
import shutil
import threading
from weakref import WeakValueDictionary
from datetime import datetime, timezone
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import BackgroundTasks, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import Field, HttpUrl

from backend.shared.contracts import StrictModel
from . import build, render
from .games import SUPPORTED, classify, rules_for, describe
from .brief import contract
from . import sourcing, design, agent, figma

_locks = WeakValueDictionary()
_locks_guard = threading.Lock()


def project_lock(database, project_id):
    key = (database.path, project_id)
    with _locks_guard:
        lock = _locks.get(key)
        if lock is None:
            lock = _locks[key] = threading.RLock()
        return lock


TYPES = {
 "idle": ("원정 시작", ["자동 전투","레벨업","장비 강화","보스전","진행 저장과 방치 보상"]),
 "custom": ("앱 실행", ["사용자 요구사항에 맞춘 웹 앱"]),
 "portfolio": ("작업 분야 보기", ["프로필","작업 분야","문의서 작성"]),
 "runner": ("달리기 시작", ["점프","슬라이드","별 수집"]),
 "apparel": ("컬렉션 보기", ["브랜드 룩북","색상과 사이즈별 재고","쇼핑백","주문서 저장"]),
 "workspace": ("기록 추가", ["기록 추가","검색","기기 내 저장","CSV 내보내기"]),
 "quiz": ("시작하기", ["객관식 퀴즈","해설","점수","다시 풀기"]),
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


class CodeRequest(StrictModel):
    version: int = Field(ge=0,strict=True)
    request: str = Field(min_length=1,max_length=1000)
    figma_desktop: str | None = Field(default=None, max_length=1000)
    figma_mobile: str | None = Field(default=None, max_length=1000)
    background: bool = False
    visual_review: bool = False


class RetryBuild(StrictModel):
    version: int = Field(ge=0,strict=True)


class ExternalLink(StrictModel):
    version: int = Field(ge=1)
    label: str = Field(min_length=1,max_length=40)
    url: HttpUrl | None


class ProfileEdit(StrictModel):
    version: int = Field(ge=1)
    brand: str = Field(min_length=1,max_length=30)
    headline: str = Field(min_length=1,max_length=80)
    intro: str = Field(min_length=1,max_length=250)
    services: list[str] = Field(min_length=1,max_length=8)


def clean(text):
    text=re.sub(r"(?i)(?:sk-|tvly-|bearer\s+|api[_ -]?key\s*[:=]\s*)[\w.-]+|\S+@\S+|\+?\d[\d .-]{7,}\d|https?://\S+", "[비공개]", text)
    return re.sub(r"[가-힣]{2,4}(?:님|씨)|(?:이름|성명|주소|연락처)\s*[:：]\s*\S+","[비공개]",text)


def plan(model, request, old, force_code=False):
    kind=model["kind"]
    title=model["name"]
    topic = model.get("topic", title)
    proposed = model.get("proposed", {})
    brief = contract(topic, model.get("mode") == "LIVE", kind)
    game, reason = classify(topic, proposed)
    kind = "custom" if force_code else brief["kind"]
    if kind=="custom":
        reason=""
    name = clean(title)
    if kind == "unsupported" or reason:
        return dict(kind="unsupported", name=name, message=reason+" "+SUPPORTED if reason else brief["summary"])
    action,scope=TYPES[kind]
    brand=name.split()[0][:12] if name.split() else "프로토타입"
    if kind=="interview":
        brand="답변연습실"
    values=dict(theme=old.get("theme","light"),compact=old.get("compact",False),
                search=old.get("search",kind in ("shop","cafe","booking","school")))
    if old.get("link"):
        values["link"]=old["link"]
    if kind=="custom":
        pass
    elif kind=="idle":
        from .idle import settings
        values["rules"]=settings(topic,request,old.get("rules") if old.get("kind")=="idle" else None)
    elif kind == "portfolio":
        if request and request!="홈페이지 편집":
            raise HTTPException(422,"결과물 화면에서 소개 내용을 수정하세요.")
        brand=old.get("brand",brand)
        values.update(headline=old.get("headline",name),intro=old.get("intro",clean(model["pitch"])),
                      services=old.get("services",[clean(x) for x in model["features"]]))
    elif kind == "apparel":
        if request and request != "상품 구성 변경":
            raise HTTPException(422, "결과물 화면의 상품 관리에서 변경하세요.")
        named = re.search(r"(?:브랜드명|상호|이름)\s*[:=]?\s*([가-힣A-Za-z0-9_-]{2,20})",name)
        brand = old.get("brand") if old.get("kind") == kind else (named[1] if named else "NOL STUDIO")
        values["products"] = old.get("products") or sourcing.collection(topic,model["price"])
    elif kind in ("quiz","workspace"):
        if request:
            raise HTTPException(422, "이 유형은 제작 후 규칙 변경을 지원하지 않습니다.")
        if old.get("kind")==kind and old.get("spec"):
            values["spec"]=old["spec"]
        elif model.get("mode")!="LIVE":
            values["spec"]=design.sample(kind,name)
    elif kind in ("dodge", "bakery", "runner"):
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
    return dict(release=5,kind=kind,action=action,scope=scope,brand=brand,name=name,items=items,
                price=model["price"],pitch=clean(model["pitch"]),audience=clean(model["audience"]).split(".")[0][:28],
                features=[clean(x) for x in model["features"]], **values)


def check(path, kind):
    if not __debug__:
        raise RuntimeError("검수에는 Python 기본 실행 모드가 필요합니다.")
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
        errors=[]
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(5000)
        page.goto((path/"index.html").as_uri())
        page.wait_for_selector("#start")
        if 'id="outbound"' in (path/"index.html").read_text(encoding="utf-8"):
            page.wait_for_selector("#outbound")
            assert page.locator("#outbound").get_attribute("href").startswith("https://")
        page.screenshot(path=path/"preview.png")
        for width in (390,1200):
            page.set_viewport_size(dict(width=width,height=800))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if kind == "apparel" and width == 390:
                from .checks import exercise
                page.screenshot(path=path/"mobile.png")
                exercise(page,kind)
                page.evaluate("localStorage.clear()")
                page.reload()
        page.click("#start")
        if kind in ("apparel","quiz","runner","workspace","portfolio","idle"):
            from .checks import exercise
            exercise(page,kind)
        elif kind in ("shop","cafe","booking","school"):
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
        if errors:
            raise ValueError("결과물 스크립트 오류")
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


def build_state(db, pid):
    row = db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='build'", (pid,)).fetchone()
    return json.loads(row[0]) if row else {}


def saved_request(db,pid):
    row = db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='delivery_request'",(pid,)).fetchone()
    return json.loads(row[0]) if row else {}


def recover_deliveries(database,mode=None):
    """Start saved requests that had no model call in progress, or local builds."""
    scheduled = []
    with database.transaction() as db:
        rows = db.execute("""SELECT p.project_id,p.status AS project_status, b.payload,
                             json_extract(m.payload,'$') AS mode,
                             EXISTS(SELECT 1 FROM office_notes r WHERE r.project_id=p.project_id AND r.kind='build_recovery') AS replayed
                             FROM office_notes b JOIN projects p USING(project_id)
                             LEFT JOIN office_notes m ON m.project_id=p.project_id AND m.kind='mode'
                             WHERE b.kind='build' AND json_extract(b.payload,'$.status') IN ('queued','running')""").fetchall()
        for row in rows:
            pid, state = row["project_id"], json.loads(row["payload"])
            if mode and row["mode"] and row["mode"]!=mode:
                continue
            eligible = row["project_status"]=="completed" and row["mode"] in ("LIVE","DEMO")
            if eligible and (state["status"]=="queued" or row["mode"]=="DEMO" and not row["replayed"]):
                if state["status"]=="running":
                    note(db,pid,"build_recovery",{"attempt":1})
                note(db,pid,"build",dict(step=0,status="queued",label="저장된 제작 작업 이어서 실행",
                                        version=current(db,pid).get("version")))
                scheduled.append((pid,saved_request(db,pid)))
            else:
                state.update(status="failed",label="제작 중단",
                             error="서버가 종료됐습니다. 마지막 제작 요청과 저장된 결과부터 이어갈 수 있습니다.")
                note(db,pid,"build",state)
    return scheduled


def queue_delivery(database, pid, version, options=None):
    lock = project_lock(database, pid)
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "이 프로젝트의 제작 또는 공개 작업이 진행 중입니다.")
    try:
        with database.transaction() as db:
            project = db.execute("SELECT status FROM projects WHERE project_id=?", (pid,)).fetchone()
            if not project or project[0] != "completed":
                raise HTTPException(409, "사업계획서를 먼저 저장하세요.")
            previous = current(db, pid)
            if previous.get("version", 0) != version:
                raise HTTPException(409, "최신 검수 버전을 다시 열어 주세요.")
            if build_state(db, pid).get("status") in ("queued", "running"):
                raise HTTPException(409, "이미 이 프로젝트의 제작을 요청했습니다.")
            if options is not None:
                options.setdefault("checkpoint_id",uuid4().hex)
                note(db,pid,"delivery_request",options)
            note(db, pid, "build", dict(step=0,status="queued",label="제작 대기",version=version or None))
    finally:
        lock.release()


def run_delivery(database, pid, **options):
    """The business report has already been committed before this runs."""
    with project_lock(database, pid):
        try:
            generate(database, pid, **options)
        except Exception as exc:
            detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
            with database.transaction() as db:
                old = current(db, pid)
                version = old.get("version") if old.get("verified") else None
                note(db, pid, "build", dict(step=0,status="failed",version=version,
                     label="제작 실패 · 이전 버전 유지" if version else "제작 실패 · 보고서 저장됨",
                     error=clean(str(detail))[:350]))


def generate(database,pid,request="",version=None,manual=False,catalog=None,designer=None,link=None,profile=None,
             force_code=False,design_links=None,background=False,visual_review=False,checkpoint_id=None):
    with project_lock(database,pid):
        with database.connection() as db:
            status=db.execute("SELECT status FROM projects WHERE project_id=?",(pid,)).fetchone()
            if not status:
                raise HTTPException(404,"프로젝트를 찾지 못했습니다.")
            if (manual or background) and status[0]!="completed":
                raise HTTPException(409,"보고서를 먼저 완성하세요.")
            old=current(db,pid)
            if not background and build_state(db,pid).get("status") == "queued":
                raise HTTPException(409,"이미 예약된 제작이 진행될 때까지 기다려 주세요.")
            if version is not None and old.get("version",0)!=version:
                raise HTTPException(409,"변경된 버전을 다시 열어 주세요.")
            raw=build(db,pid)
            if (old.get("kind")=="custom" and not request and old.get("verified")
                    and (folder(database,pid,old["version"])/"index.html").is_file()):
                if background:
                    # A report rerun keeps the independently reviewed website version.
                    with database.transaction() as write:
                        note(write,pid,"build",dict(step=10,label="기존 검수본 사용",status="completed",version=old["version"]))
                        write.execute("DELETE FROM office_notes WHERE project_id=? AND kind IN ('delivery_request','build_recovery')",(pid,))
                return old
            brief=db.execute("SELECT json_extract(payload,'$.kind') FROM office_notes WHERE project_id=? AND kind='brief'",(pid,)).fetchone()
            ai_requested=brief and brief[0]=="custom"
            model=plan(raw,"" if link else request,old,force_code or ai_requested or old.get("kind")=="custom")
            if model["kind"]=="custom" and not (force_code or (link and old.get("kind")=="custom") or designer):
                if manual:
                    raise HTTPException(409, "이 프로젝트는 결과물 탭에서 LIVE 개발을 요청하세요.")
                model=dict(kind="unsupported",name=model["name"],message="LIVE 개발 모델이 연결되지 않았습니다.")
            if profile:
                if model["kind"]!="portfolio":
                    raise HTTPException(409,"개인 홈페이지에서만 사용할 수 있습니다.")
                model.update(profile.model_dump(exclude={"version"}))
            if link:
                if link.url:
                    model["link"]=link.model_dump(mode="json",exclude={"version"})
                else:
                    model.pop("link",None)
            if catalog:
                if model["kind"] != "apparel":
                    raise HTTPException(409, "의류몰에서만 상품을 편집할 수 있습니다.")
                model.update(brand=catalog.brand, products=[p.model_dump() for p in catalog.products])
            if old and not request and not background and all(old.get(k)==v for k,v in model.items()) and (
                old.get("status") == "unsupported" or (folder(database,pid,old["version"])/"index.html").exists()
            ):
                return old
            v=db.execute("SELECT COALESCE(MAX(version),0)+1 FROM prototype_versions WHERE project_id=?",(pid,)).fetchone()[0]
        if model["kind"] == "unsupported":
            if request:
                raise HTTPException(422, model["message"])
            result = dict(**model, release=4, status="unsupported", verified=False, preview=False)
            with database.transaction() as db:
                note(db,pid,"development",result)
                note(db,pid,"build",dict(step=0, status="unsupported", label="게임 규칙 지원 범위 확인"))
                db.execute("DELETE FROM office_notes WHERE project_id=? AND kind IN ('delivery_request','build_recovery')",(pid,))
            return result
        path=folder(database,pid,v)
        while path.exists():
            v+=1
            path=folder(database,pid,v)
        def progress(step):
            with database.transaction() as db:
                note(db,pid,"build",dict(step=step,label=PHASES[step-1],status="running"))
        def remember(role,event,detail):
            with database.transaction() as db:
                row=db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='worklog'",(pid,)).fetchone()
                entries=json.loads(row[0]) if row else []
                entries.append(dict(version=v,role=role,event=event,detail=clean(str(detail))[:440],
                                    at=datetime.now(timezone.utc).isoformat(timespec="seconds")))
                note(db,pid,"worklog",entries[-100:])
        checkpoint = None
        progress(1)
        remember("총괄","제작 시작",request or model["name"])
        try:
            progress(2)
            kind=model["kind"]
            model["storage"]=path.parent.name[:20]
            if kind in ("workspace","quiz") and not model.get("spec"):
                if manual:
                    raise HTTPException(409, "새 LIVE 프로젝트에서 맞춤 설계를 진행하세요.")
                model["spec"]=designer(database,pid,model) if designer else design.sample(kind,model["name"])
            progress(3)
            doc = sourcing.dossier(raw,model) if kind=="apparel" else None
            progress(4)
            custom=kind=="custom"
            if custom:
                previous=folder(database,pid,old["version"]) if old.get("version") else None
                if link and old.get("kind")=="custom":
                    repairs,checks=agent.relink(previous,path,model)
                    if old.get("design_reference"):
                        model["design_reference"] = old["design_reference"]
                        for role in model["design_reference"]:
                            shutil.copyfile(previous/f"reference-{role}.png", path/f"reference-{role}.png")
                else:
                    references = {role: figma.read(url) for role, url in (design_links or {}).items()}
                    if references:
                        remember("디자인", "Figma 시안 불러오기", " · ".join(
                            f"{role} {frame.width}×{frame.height}" for role, frame in references.items()))
                    checkpoint = path.parent/f"checkpoint-{checkpoint_id}.json" if checkpoint_id else None
                    repairs,checks=agent.create(database,pid,path,model,raw,previous,request,progress,remember,
                                                references=references,visual_review=visual_review,checkpoint=checkpoint)
                    if references:
                        model["design_reference"] = {role: {"name": frame.name, "width": frame.width,
                                                            "height": frame.height}
                                                     for role, frame in references.items()}
            else:
                html=render(model)
                progress(5)
                path.mkdir(parents=True)
                (path/"index.html").write_text(html,encoding="utf-8")
                progress(6)
                if doc:
                    sourcing.export(path,doc)
                progress(7)
                repairs=[]
                for attempt in range(2):
                    progress(8)
                    try:
                        check(path,kind)
                        break
                    except Exception as exc:
                        if attempt:
                            message="검수 실패로 직전 버전을 유지했습니다." if old else "브라우저 검수 실패 · Chrome 또는 Edge 상태를 확인하고 재시도하세요."
                            if manual:
                                raise HTTPException(409,message) from exc
                            raise RuntimeError(message) from exc
                        repairs.append(type(exc).__name__)
                        # A bounded layout repair, then rerun the complete interaction suite.
                        html=html.replace("</style>", "html{overflow-wrap:anywhere} img,canvas,input,select,textarea{max-width:100%} main,section,article,div{min-width:0} </style>",1)
                        (path/"index.html").write_text(html,encoding="utf-8")
            progress(9)
            content=(path/"index.html").read_bytes()
            with ZipFile(path/"source.zip","w",compression=ZIP_DEFLATED) as archive:
                archive.writestr("index.html",content)
                if custom:
                    for file in ("body.html","style.css","app.js","requirements.json"):
                        archive.write(path/file,file)
                    if (path/"assets.json").is_file():
                        archive.write(path/"assets.json","assets.json")
            digest=hashlib.sha256(content).hexdigest()
            if not custom:
                checks = ["390px · 1200px 첫 화면 폭", "주요 조작 흐름", "스크립트 오류 확인"]
                if kind == "apparel":
                    checks[1] = "390px · 1200px 필터, 사이즈, 쇼핑백, 주문서 저장"
            if model.get("link"):
                checks.append("외부 링크 표시 및 HTTPS 형식")
            result=dict(**model, version=v,verified=True,preview=(path/"preview.png").exists(),mobile_preview=(path/"mobile.png").exists(),
                        digest=digest,checks=checks,zip_digest=hashlib.sha256((path/"source.zip").read_bytes()).hexdigest(),
                        repairs=repairs, created=datetime.now(timezone.utc).isoformat(timespec="seconds"),mode=raw["mode"],
                        request=clean(request) or "승인안 반영", source_ids=raw["source_ids"],
                        path=str(path.relative_to(database.path.parent)), engine="agent" if custom else "structured" if model.get("spec") and designer else "local")
            with database.transaction() as db:
                if manual and db.execute("SELECT status FROM projects WHERE project_id=?",(pid,)).fetchone()[0]!="completed":
                    raise HTTPException(409,"재무안이 변경됐습니다.")
                note(db,pid,"development",result)
                if kind in ("idle","custom"):
                    note(db,pid,"brief",contract(raw["topic"],raw["mode"]=="LIVE",ai_code=kind=="custom"))
                if doc:
                    note(db,pid,"sourcing",doc)
                if kind=="apparel":
                    from backend.commerce import store
                    store.ensure(db,pid,result)
                note(db,pid,"build",dict(step=10,label="검수 통과 · 공개 대기",status="completed",version=v))
                db.execute("INSERT INTO prototype_versions VALUES (?,?,?)",(pid,v,json.dumps(result,ensure_ascii=False)))
                db.execute("DELETE FROM office_notes WHERE project_id=? AND kind IN ('delivery_request','build_recovery')",(pid,))
            if checkpoint:
                try:
                    checkpoint.unlink(missing_ok=True)
                except OSError:
                    pass
            remember("총괄","검수본 저장"," · ".join(checks))
            return result
        except Exception as error:
            remember("총괄","제작 중단",str(error))
            with database.transaction() as db:
                if old.get("verified") and manual:
                    note(db,pid,"build",dict(step=10,label="수정 실패 · 이전 검수본 유지",status="completed",version=old["version"]))
                else:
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
            build_info = build_state(db,pid)
            if not result or (result.get("verified") and not (folder(database,pid,result["version"])/"index.html").exists()):
                missing = bool(result.get("verified"))
                return dict(status="failed" if missing else build_info.get("status","waiting"),
                            version=result.get("version",0),name="웹 결과물",
                            missing=missing,
                            message=build_info.get("error") or build_info.get("label") or "제작을 다시 요청할 수 있습니다.")
            if result.get("status")=="unsupported" and result.get("release",1)<5:
                raw=build(db,pid)
                if contract(raw["topic"],raw["mode"]=="LIVE")["kind"]=="idle":
                    return generate(database,pid,manual=True)
            if result.get("release",1)<4:
                raw=build(db,pid)
                expected=contract(raw["topic"],raw["mode"]=="LIVE")["kind"]
                if expected in ("workspace","quiz","custom") and raw["mode"]=="LIVE":
                    return result or dict(status="unsupported",name=raw["name"],message="새 프로젝트에서 맞춤 설계를 진행하세요.")
                if expected!=result.get("kind") or result.get("status")!="unsupported":
                    return generate(database,pid,manual=True)
        if result.get("status") == "unsupported":
            return result
        return result

    app.state.load_delivery=load
    from .publish import install as install_publish
    install_publish(app,database,load,folder,project_lock)

    @app.post("/projects/{project_id}/development/code")
    def develop(project_id:str,body:CodeRequest,request:Request,background_tasks:BackgroundTasks):
        if (request.headers.get("x-office-action")!="develop" or
                request.headers.get("sec-fetch-site","same-origin")!="same-origin"):
            raise HTTPException(403,"프로젝트 결과물 화면에서 요청하세요.")
        if app.state.mode!="live" or not app.state.runner.designer:
            raise HTTPException(409,"AI 코드 작성은 LIVE 프로젝트에서 사용할 수 있습니다.")
        if not body.request.strip():
            raise HTTPException(422,"바꿀 내용을 입력하세요.")
        with database.connection() as db:
            mode=db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='mode'",(project_id,)).fetchone()
            if not mode or json.loads(mode[0])!="LIVE":
                raise HTTPException(409,"LIVE 프로젝트를 확인하세요.")
        try:
            links = {k: v.strip() for k, v in (("desktop", body.figma_desktop), ("mobile", body.figma_mobile))
                     if v and v.strip()}
            for role,url in links.items():
                file_key,node_id=figma.frame_id(url)
                links[role]=f"https://www.figma.com/design/{file_key}?node-id={node_id.replace(':','-')}"
            options = dict(request=clean(body.request.strip()), version=body.version, manual=True,
                           force_code=True,design_links=links,visual_review=body.visual_review)
            if body.background:
                queue_delivery(database,project_id,body.version,options)
                background_tasks.add_task(run_delivery,database,project_id,background=True,**options)
                from fastapi.responses import JSONResponse
                return JSONResponse({"status":"queued"},status_code=202)
            return generate(database,project_id,**options)
        except (RuntimeError,ValueError) as error:
            raise HTTPException(409,clean(str(error))[:380]) from error

    @app.post("/projects/{project_id}/development/retry",status_code=202)
    def retry_build(project_id:str,body:RetryBuild,request:Request,background_tasks:BackgroundTasks):
        if (request.headers.get("x-office-action")!="develop" or
                request.headers.get("sec-fetch-site","same-origin")!="same-origin"):
            raise HTTPException(403,"프로젝트 결과물 화면에서 요청하세요.")
        with database.connection() as db:
            mode=db.execute("SELECT json_extract(payload,'$') FROM office_notes WHERE project_id=? AND kind='mode'",
                            (project_id,)).fetchone()
            if mode and mode[0]!=app.state.mode.upper():
                raise HTTPException(409,"프로젝트를 만든 실행 모드로 연결하세요.")
            last=saved_request(db,project_id) if build_state(db,project_id).get("status")=="failed" else {}
        options=last if last.get("version")==body.version else dict(version=body.version)
        if options.get("force_code") and app.state.mode!="live":
            raise HTTPException(409,"LIVE 서버에서 마지막 AI 제작을 다시 요청하세요.")
        queue_delivery(database,project_id,body.version,options)
        background_tasks.add_task(run_delivery,database,project_id,background=True,
                                  designer=app.state.runner.designer,**options)
        return {"status":"queued"}

    @app.post("/projects/{project_id}/development/link")
    def update_link(project_id:str,body:ExternalLink):
        if body.url and (body.url.scheme!="https" or body.url.username or body.url.password or
                         not body.url.host or "." not in body.url.host or body.url.host.endswith(".local")):
            raise HTTPException(422,"공개된 HTTPS 주소를 입력하세요.")
        if not body.label.strip() or clean(body.label)!=body.label:
            raise HTTPException(422,"버튼에 표시할 문구를 확인하세요.")
        return generate(database,project_id,"외부 링크 변경",body.version,True,link=body)

    @app.post("/projects/{project_id}/development/profile")
    def update_profile(project_id:str,body:ProfileEdit):
        texts=[body.brand,body.headline,body.intro,*body.services]
        if any(not x.strip() or clean(x)!=x for x in texts) or any(len(x)>100 for x in body.services):
            raise HTTPException(422,"연락처와 링크를 제외하고 작업 분야를 각각 100자 이내로 입력하세요.")
        return generate(database,project_id,"홈페이지 편집",body.version,True,profile=body)

    @app.post("/projects/{project_id}/development/catalog")
    def update_catalog(project_id:str,body:sourcing.Catalog):
        labels=[(x.name.strip(),x.color.strip()) for x in body.products]
        if (not body.brand.strip() or len(set(labels))!=len(labels)
                or any(not name or not color for name,color in labels)
                or any(clean(v)!=v for v in [body.brand,*(s for pair in labels for s in pair)])
                or any(not 0<=n<=99999 for x in body.products for n in x.stock)):
            raise HTTPException(422, "상품명·색상 중복, 연락처 또는 재고 범위(0~99,999)를 확인하세요.")
        return generate(database,project_id,"상품 구성 변경",body.version,True,body)

    @app.get("/projects/{project_id}/development/sourcing")
    def sourcing_files(project_id:str):
        info=load(project_id)
        if info.get("kind")!="apparel":
            raise HTTPException(404,"사입 자료가 없습니다.")
        return FileResponse(folder(database,project_id,info["version"])/"sourcing.zip",filename="sourcing.zip")

    @app.get("/projects/{project_id}/development")
    def development(project_id:str):
        result=load(project_id)
        with database.connection() as db:
            result["history"]=[dict(version=r[0],request=r[1]) for r in db.execute(
                "SELECT version,json_extract(payload,'$.request') FROM prototype_versions WHERE project_id=? ORDER BY version DESC",(project_id,))]
            from backend.shared.topics import apparel
            selected=db.execute("SELECT selected_idea,prompt FROM projects WHERE project_id=?",(project_id,)).fetchone()
            result["commerce"]=result.get("kind")=="apparel" or apparel(selected[0] or selected[1])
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
        if version is None and not info.get("verified"):
            raise HTTPException(409,"보고서는 완료됐으며 웹 검수본은 아직 준비되지 않았습니다.")
        v=version if version is not None else info["version"]
        with database.connection() as db:
            if not db.execute("SELECT 1 FROM prototype_versions WHERE project_id=? AND version=?",(project_id,v)).fetchone():
                raise HTTPException(404,"저장된 버전이 없습니다.")
        return FileResponse(folder(database,project_id,v)/"index.html",headers={"Cache-Control":"no-store",
            "Content-Security-Policy":"frame-src 'self'; default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"})

    @app.get("/projects/{project_id}/development/preview")
    def preview(project_id:str,mobile:bool=False):
        info=load(project_id)
        if not info.get("mobile_preview" if mobile else "preview"):
            raise HTTPException(404,"미리보기를 생성하지 못했습니다.")
        return FileResponse(folder(database,project_id,info["version"])/("mobile.png" if mobile else "preview.png"),
                            headers={"Cache-Control":"no-store"})

    @app.get("/projects/{project_id}/development/reference/{role}")
    def reference(project_id: str, role: str):
        info = load(project_id)
        if role not in ("desktop", "mobile") or role not in info.get("design_reference", {}):
            raise HTTPException(404, "이 화면에 적용한 Figma 시안이 없습니다.")
        return FileResponse(folder(database, project_id, info["version"])/f"reference-{role}.png",
                            media_type="image/png", headers={"Cache-Control":"no-store"})

    @app.get("/projects/{project_id}/development/source")
    def source(project_id:str):
        info=load(project_id)
        if info.get("status") == "unsupported":
            raise HTTPException(422, info["message"])
        if not info.get("verified"):
            raise HTTPException(409,"내려받을 검수본이 아직 없습니다.")
        return FileResponse(folder(database,project_id,info["version"])/"source.zip",
                            filename=f"prototype-v{info['version']}.zip")
