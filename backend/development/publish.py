"""Publish a single reviewed file to a project-owned Netlify site."""
import hashlib
import io
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Literal
from zipfile import ZipFile, ZIP_DEFLATED

import httpx
from fastapi import HTTPException, Request
from pydantic import Field

from backend.shared.contracts import StrictModel

API = "https://api.netlify.com/api/v1"
BASE = "/projects/{project_id}/development/release"


class Approval(StrictModel):
    version: int = Field(ge=1, strict=True)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    action: Literal["publish", "verify"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read(db, pid):
    row = db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='release'",(pid,)).fetchone()
    return json.loads(row[0]) if row else {}


def public(state):
    return {k:v for k,v in state.items() if k not in ("site","deploy")}


def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-zA-Z0-9-]{4,100}",value):
        raise ValueError("배포 식별자 오류")
    return value


def deploy(state, content, save):
    token = os.getenv("NETLIFY_AUTH_TOKEN","").strip()
    if not token:
        raise HTTPException(409,".env에 NETLIFY_AUTH_TOKEN을 설정하고 AI OFFICE를 다시 시작하세요.")
    headers={"Authorization":"Bearer "+token}
    data=io.BytesIO()
    with ZipFile(data,"w",compression=ZIP_DEFLATED) as archive:
        archive.writestr("index.html",content)
    with httpx.Client(timeout=25,follow_redirects=False) as client:
        if not state.get("site"):
            site=client.post(API+"/sites",headers=headers,json={}).raise_for_status().json()
            state.update(site=identifier(site["id"]),url="https://"+identifier(site["name"])+".netlify.app/")
            save(state)
        response=client.post(API+"/sites/"+identifier(state["site"])+"/deploys",
                             headers={**headers,"Content-Type":"application/zip"},content=data.getvalue())
        if response.is_error:
            state.update(status="failed")
            save(state)
        state.update(deploy=identifier(response.raise_for_status().json()["id"]),status="pending")
        save(state)


def verify(state):
    if not re.fullmatch(r"https://[a-zA-Z0-9-]+\.netlify\.app/",state.get("url","")):
        return False
    # No API credentials on the public origin. Compare the actual served bytes.
    with httpx.Client(timeout=8,follow_redirects=False) as client:
        for delay in (0,1,2):
            time.sleep(delay)
            try:
                r=client.get(state["url"],headers={"Cache-Control":"no-cache"})
                if r.status_code==200 and hashlib.sha256(r.content).hexdigest()==state["digest"]:
                    return True
            except httpx.HTTPError:
                continue
    return False


def install(app,database,load,folder,lock):
    @app.get(BASE)
    def get_release(project_id:str):
        info=load(project_id)
        with database.connection() as db:
            state=read(db,project_id)
        return dict(configured=bool(os.getenv("NETLIFY_AUTH_TOKEN","").strip()),
                    current=info.get("version"), release=public(state))

    @app.post(BASE)
    def release(project_id:str,body:Approval,request:Request):
        if (request.headers.get("x-office-action")!="release"
                or request.headers.get("sec-fetch-site","same-origin")!="same-origin"
                or request.url.hostname not in ("127.0.0.1","localhost","::1","testserver")
                or request.client is None or request.client.host not in ("127.0.0.1","::1","testclient")):
            raise HTTPException(403,"로컬 프로젝트 화면에서 공개를 승인하세요.")

        def save(state):
            with database.transaction() as db:
                db.execute("INSERT OR REPLACE INTO office_notes VALUES (?, 'release', ?)",
                           (project_id,json.dumps(state,ensure_ascii=False)))

        with lock(database,project_id):
            with database.connection() as db:
                row=db.execute("""SELECT p.status,n.payload FROM projects p JOIN office_notes n USING(project_id)
                                   WHERE project_id=? AND kind='development'""",(project_id,)).fetchone()
                state=read(db,project_id)
            info=json.loads(row[1]) if row else {}
            if (not row or row[0]!="completed" or not info.get("verified")
                    or info.get("version")!=body.version or info.get("digest")!=body.digest):
                raise HTTPException(409,"최신 검수본을 다시 확인하세요.")
            path=folder(database,project_id,body.version)/"index.html"
            if not path.is_file() or hashlib.sha256(content:=path.read_bytes()).hexdigest()!=body.digest:
                raise HTTPException(409,"검수한 파일이 변경됐습니다. 다시 제작하세요.")
            same=(state.get("version"),state.get("digest"))==(body.version,body.digest)
            if body.action=="verify":
                if not same or not state.get("url"):
                    raise HTTPException(409,"이 버전의 배포 기록이 없습니다.")
            elif same and state.get("status")=="published":
                return public(state)
            elif same and state.get("status")=="pending":
                raise HTTPException(409,"이미 전송한 버전입니다. 공개 주소를 다시 확인하세요.")
            else:
                if not os.getenv("NETLIFY_AUTH_TOKEN","").strip():
                    raise HTTPException(409,"Netlify 토큰을 먼저 설정하세요.")
                state.update(version=body.version,digest=body.digest,status="sending",approved_at=now())
                state.pop("verified_at",None)
                state.pop("deploy",None)
                save(state)
                try:
                    deploy(state,content,save)
                except (httpx.HTTPError,ValueError,KeyError,TypeError) as exc:
                    if state["status"]=="sending":
                        state["status"]="unknown" if state.get("url") else "failed"
                        save(state)
                    raise HTTPException(502,"배포 응답을 확인하지 못했습니다. Netlify에서 전송 상태를 먼저 확인하세요.") from exc
            if verify(state):
                state.update(status="published", verified_at=now())
            elif state.get("status") in ("published","sending"):
                state.update(status="unknown")
            save(state)
            return public(state)
