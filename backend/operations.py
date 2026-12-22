"""A view of actual work and approval boundaries, shared by the desk and Godot."""
import base64
import hashlib
import io
import json
import os
import re
from zipfile import ZipFile

import httpx
from fastapi import Request, HTTPException
from pydantic import Field

from backend.shared.contracts import StrictModel


def roles(tasks,notes):
    states={t["task_key"]:t["status"] for t in tasks}
    dev=notes.get("development",{})
    build=notes.get("build",{})
    step=build.get("step",0)
    version=dev.get("version")
    release=notes.get("release",{})
    trailer=notes.get("shorts",{}).get("current",{})
    def stage(n):
        if build.get("status") in ("failed","unsupported"):
            return build["status"]
        if build.get("status")=="running":
            return "completed" if step>n else "running" if step==n else "queued"
        return "completed" if dev.get("verified") else "queued"
    def done(ok,ready=False):
        return "completed" if ok else "approval" if ready else "queued"
    return [
        {"team":"기획","jobs":[
            ["아이디어 기획","후보와 고객 문제",states.get("discover","queued")],
            ["시장 조사","검색 기록과 출처",states.get("research","queued")],
            ["사업 전략","경쟁 비교와 위험",states.get("strategy","queued")],
            ["재무 설계","손익과 시나리오",states.get("finance","queued")],
            ["통합 보고","사업계획서",states.get("report","queued")]]},
        {"team":"개발","jobs":[
            ["제품 설계","요구사항과 검수 기준",stage(2)],
            ["구현","웹 소스와 화면",stage(5)],
            ["품질 검수","PC·모바일 브라우저",stage(8)],
            ["버전 관리","검수본과 소스 ZIP",stage(9)],
            ["배포","공개 주소 확인",done(release.get("status")=="published" and release.get("version")==version,dev.get("verified"))]]},
        {"team":"마케팅","jobs":[
            ["채널 설계","캠페인과 예산",states.get("marketing","queued")],
            ["광고 문안","홍보 카피",states.get("marketing","queued")],
            ["영상 제작","세로 영상과 자막",done(trailer.get("revision"),states.get("report")=="completed")],
            ["콘텐츠 게시","YouTube 비공개 업로드",done(trailer.get("video_id"),trailer.get("revision"))],
            ["성과 분석","실제 채널 성과",done(trailer.get("stats") or notes.get("performance"),trailer.get("video_id"))]]}
    ]


class Snapshot(StrictModel):
    version: int = Field(strict=True,ge=1)
    digest: str = Field(pattern="^[0-9a-f]{64}$")
    repository: str = Field(pattern=r"^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$")


def repository():
    repo=os.getenv("AI_OFFICE_GITHUB_REPO","")
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+",repo) or repo.split("/")[1] in (".",".."):
        return ""
    return repo if os.getenv("AI_OFFICE_GITHUB_TOKEN") else ""


def connections(notes):
    from backend.shorts.youtube import TOKEN

    version = notes.get("development", {}).get("version")
    release = notes.get("release", {})
    current_video = notes.get("shorts", {}).get("current", {})
    snapshot = notes.get("snapshot", {})
    return [
        dict(service="Figma", configured=bool(os.getenv("FIGMA_ACCESS_TOKEN", "").strip()),
             verified=bool(notes.get("development", {}).get("design_reference"))),
        dict(service="Netlify", configured=bool(os.getenv("NETLIFY_AUTH_TOKEN", "").strip()),
             verified=bool(version and release.get("status")=="published" and release.get("version")==version)),
        dict(service="GitHub", configured=bool(repository()),
             verified=bool(version and snapshot.get("commit") and snapshot.get("request", {}).get("version")==version)),
        dict(service="YouTube", configured=TOKEN.is_file(), verified=bool(current_video.get("video_id"))),
    ]


def install(app,database,status):
    from backend.development.runtime import current,folder,project_lock,note

    @app.get("/projects/{project_id}/operations")
    def operations(project_id:str):
        state=status(project_id)
        with database.connection() as db:
            notes={r[0]:json.loads(r[1]) for r in db.execute(
                "SELECT kind,payload FROM office_notes WHERE project_id=? AND kind IN ('development','build','release','shorts','performance','worklog','snapshot')",
                (project_id,))}
        return dict(teams=roles(state["tasks"],notes),log=notes.get("worklog",[]),
                    repository=repository(),snapshot=notes.get("snapshot",{}),connections=connections(notes))

    @app.post("/projects/{project_id}/development/github")
    def github(project_id:str,body:Snapshot,request:Request):
        if (request.headers.get("x-office-action")!="github" or request.headers.get("sec-fetch-site","same-origin")!="same-origin"
                or request.url.hostname not in ("127.0.0.1","localhost","::1","testserver")
                or request.client is None or request.client.host not in ("127.0.0.1","::1","testclient")):
            raise HTTPException(403,"로컬 결과물 화면에서 승인하세요.")
        if not repository() or body.repository!=repository():
            raise HTTPException(409,"GitHub 저장소 설정이 변경됐습니다.")
        with project_lock(database,project_id):
            if status(project_id)["status"]!="completed":
                raise HTTPException(409,"프로젝트가 끝난 후 실행하세요.")
            with database.connection() as db:
                dev=current(db,project_id)
                row=db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='snapshot'",(project_id,)).fetchone()
            if not dev.get("verified") or dev.get("version")!=body.version or dev.get("digest")!=body.digest:
                raise HTTPException(409,"최신 검수본을 확인하세요.")
            if row and json.loads(row[0]).get("request")==body.model_dump():
                return json.loads(row[0])
            target=folder(database,project_id,body.version)
            data=(target/"source.zip").read_bytes()
            if hashlib.sha256(data).hexdigest()!=dev.get("zip_digest"):
                raise HTTPException(409,"검수한 ZIP이 아니거나 구버전입니다. 다시 제작하세요.")
            with ZipFile(io.BytesIO(data)) as z:
                if hashlib.sha256(z.read("index.html")).hexdigest()!=body.digest:
                    raise HTTPException(409,"검수본과 ZIP이 일치하지 않습니다.")
            location=f"ai-office/{target.parent.name[:20]}/v{body.version}/source.zip"
            try:
                result=httpx.put(f"https://api.github.com/repos/{body.repository}/contents/{location}",
                       headers={"Authorization":"Bearer "+os.environ["AI_OFFICE_GITHUB_TOKEN"]},
                       json={"message":f"AI OFFICE reviewed build v{body.version}","content":base64.b64encode(data).decode()},
                       timeout=25,follow_redirects=False)
                if result.status_code!=201:
                    raise ValueError("upload")
                commit=result.json()["commit"]["sha"]
            except (httpx.HTTPError,ValueError,KeyError,TypeError) as exc:
                raise HTTPException(502,"GitHub 저장소 권한과 같은 경로의 기존 파일을 확인하세요.") from exc
            outcome=dict(request=body.model_dump(),path=location,commit=commit)
            with database.transaction() as db:
                note(db,project_id,"snapshot",outcome)
            return outcome

