"""Project-specific trailer versions. Upload is explicit and always private."""
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from filelock import FileLock, Timeout
from pydantic import Field, StringConstraints

from backend.development.runtime import clean
from backend.shared.contracts import StrictModel
from . import youtube
from .render import render
from . import capture

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=66)]


class Script(StrictModel):
    record_screen: bool = False
    title: Line
    lines: list[Line] = Field(min_length=3, max_length=6)


class Publish(StrictModel):
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")
    visibility: Literal["private"]


def draft(project, marketing, research, last):
    def excerpt(value):
        plain = re.sub(r"\[[DSTFM]\d+\]", "", clean(value)).strip()
        return plain[:63] + "…" if len(plain) > 65 else plain

    title = excerpt(project["selected_idea"] or research["business_name"])
    lines = [excerpt(research["problem"]), excerpt(marketing["brand_message"])]
    copies = marketing.get("ad_copy") or []
    index = 0
    stats = last.get("stats", {})
    if stats.get("viewCount") and stats.get("likeCount") is not None:
        if stats["likeCount"] * 100 < stats["viewCount"] and len(copies) > 1:
            index = 1
            lines[0] = excerpt(research["solution"])
    lines.append(excerpt(copies[index]) if copies else "지금 첫 체험을 시작하세요.")
    return {"title": title, "lines": lines}


def install(app, database, repo, guard, live):
    base = "/projects/{project_id}/shorts"
    root = database.path.parent / "shorts"

    def load(pid):
        project = repo.get_project(pid)
        if not project or project["status"] != "completed":
            raise HTTPException(409, "사업계획서를 먼저 완료하세요.")
        with database.connection() as db:
            row = db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='shorts'", (pid,)).fetchone()
        return project, json.loads(row[0]) if row else {}

    def save(pid, state):
        with database.transaction() as db:
            db.execute("INSERT OR REPLACE INTO office_notes VALUES (?, 'shorts', ?)",
                       (pid, json.dumps(state, ensure_ascii=False)))

    def folder(pid):
        return root / hashlib.sha256((str(database.path) + pid).encode()).hexdigest()[:32]

    def authorize(pid, request):
        guard(pid)
        if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            raise HTTPException(403, "프로젝트 화면에서 실행하세요.")
        if request.headers.get("x-office-action") != "shorts":
            raise HTTPException(403, "쇼츠 작업 요청을 확인하세요.")
        load(pid)
        folder(pid).mkdir(parents=True, exist_ok=True)
        try:
            return FileLock(folder(pid) / "work.lock", timeout=0).acquire()
        except Timeout:
            raise HTTPException(409, "이미 작업 중입니다. 잠시 후 다시 확인하세요.") from None

    @app.get(base)
    def get_shorts(project_id: str):
        project, state = load(project_id)
        current = state.get("current", {})
        suggestion = draft(project, repo.get_result(project_id, "marketing")["data"],
                           repo.get_result(project_id, "research")["data"], current)
        from backend.development.runtime import current as get_build
        with database.connection() as db:
            site=get_build(db,project_id)
        can_record=bool(site.get("verified") and site.get("kind") in capture.SUPPORTED and site.get("digest"))
        if not current and site.get("kind")=="idle":
            suggestion=dict(title="등불의 숲",lines=["작은 파수꾼이 달빛 숲을 탐험합니다.","자동 전투로 금화를 모으고 성운 검을 강화하세요.","보스에게 섬광을 쏴 보세요. 몇 층까지 갈 수 있을까요?"])
        return dict(suggestion=suggestion, current=current, recordable=can_record, connected=live and youtube.TOKEN.is_file(),
                    history=[v for v in state.get("versions", {}).values() if v.get("video_id")])

    @app.post(base + "/render")
    def produce(project_id: str, script: Script, request: Request):
        with authorize(project_id, request):
            project, state = load(project_id)
            versions = state.setdefault("versions", {})
            fingerprint=script.model_dump_json(exclude={"record_screen"}).encode()
            if script.record_screen:
                from backend.development.runtime import current as get_build, folder as version_path
                with database.connection() as db:
                    site=get_build(db,project_id)
                if not site.get("verified") or site.get("kind") not in capture.SUPPORTED:
                    raise HTTPException(409,"이 버전은 화면 녹화를 지원하지 않습니다.")
                html=version_path(database,project_id,site["version"])/"index.html"
                if not html.exists() or hashlib.sha256(html.read_bytes()).hexdigest()!=site.get("digest"):
                    raise HTTPException(409,"검수본 파일을 다시 확인하세요.")
                fingerprint+=site["digest"].encode()
            revision = hashlib.sha256(fingerprint).hexdigest()[:32]
            destination = folder(project_id) / revision
            if not destination.is_dir():
                try:
                    with TemporaryDirectory(dir=folder(project_id)) as temp:
                        path = Path(temp)
                        seconds = render(path, script.lines, script.title)
                        if script.record_screen:
                            try:
                                capture.preview(path,html,site["kind"],seconds)
                            except Exception as exc:
                                raise HTTPException(503,"브라우저 녹화 실패 · 원본 실행과 FFmpeg를 확인하세요.") from exc
                        finished = path / "ready"
                        finished.mkdir()
                        for name in ("short.mp4", "captions.srt"):
                            (path / name).replace(finished / name)
                        (finished / "duration").write_text(str(seconds), encoding="ascii")
                        finished.rename(destination)
                except (OSError, subprocess.SubprocessError) as error:
                    raise HTTPException(503, "영상 제작 실패 · Windows 한국어 음성과 FFmpeg를 확인하세요.") from error
            entry = versions.setdefault(revision, dict(**script.model_dump(), revision=revision,
                                        seconds=float((destination / "duration").read_text(encoding="ascii"))))
            state["current"] = entry
            save(project_id, state)
            return entry

    @app.get(base + "/media/{revision}/{filename}")
    def media(project_id: str, revision: str, filename: Literal["short.mp4", "captions.srt"]):
        _, state = load(project_id)
        if not re.fullmatch(r"[0-9a-f]{32}", revision) or revision not in state.get("versions", {}):
            raise HTTPException(404, "영상을 먼저 제작하세요.")
        path = folder(project_id) / revision / filename
        if not path.is_file():
            raise HTTPException(404, "파일이 없습니다. 영상을 다시 만들어 주세요.")
        return FileResponse(path, media_type="video/mp4" if filename.endswith("mp4") else "application/x-subrip")

    @app.post(base + "/upload")
    def publish(project_id: str, body: Publish, request: Request):
        with authorize(project_id, request):
            _, state = load(project_id)
            entry = state.get("current", {})
            if entry.get("revision") != body.revision or entry.get("uploading") or entry.get("video_id"):
                raise HTTPException(409, "제작 버전과 업로드 이력을 확인하세요.")
            if not live or not youtube.TOKEN.is_file():
                raise HTTPException(409, "LIVE 모드에서 YouTube 계정을 연결하세요.")
            path = folder(project_id) / body.revision / "short.mp4"
            if not path.is_file() or any(c in entry["title"] for c in "<>"):
                raise HTTPException(422, "영상 파일과 제목을 확인하세요.")
            try:
                api = youtube.service()
            except Exception as error:
                raise HTTPException(503, "YouTube 계정을 다시 연결하세요.") from error
            state["versions"][body.revision] = entry
            entry["uploading"] = True
            save(project_id, state)
            try:
                entry["video_id"] = youtube.upload(api, path, entry["title"])
            except Exception as error:
                raise HTTPException(502, "중복 전송 방지를 위해 중지했습니다. YouTube Studio에서 전송 결과를 확인하세요.") from error
            entry.pop("uploading")
            save(project_id, state)
            return entry

    @app.post(base + "/stats")
    def statistics(project_id: str, request: Request):
        with authorize(project_id, request):
            _, state = load(project_id)
            entry = state.get("current", {})
            if not live or not entry.get("video_id"):
                raise HTTPException(409, "업로드한 영상을 선택하세요.")
            try:
                entry["stats"] = youtube.metrics(youtube.service(), entry["video_id"])
            except Exception as error:
                raise HTTPException(502, "YouTube 통계 조회 실패 · 계정과 영상을 확인하세요.") from error
            entry["checked"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            state["versions"][entry["revision"]] = entry
            save(project_id, state)
            return entry
