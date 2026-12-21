"""FastAPI routes shared by Godot and the four Agent modules."""

from __future__ import annotations

import os

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, status
from pydantic import Field

from backend.shared.contracts import ModelSetting, Role, StrictModel
from backend.shared.database import Database, DEFAULT_DATABASE_PATH
from backend.shared.demo import build_demo_handlers
from backend.shared.models.catalog import EFFORTS_BY_MODEL, MODEL_CATALOG, MODEL_IDS
from backend.shared.repository import ProjectRepository, TASK_ORDER
from backend.shared.workflow.runner import StageHandler, WorkflowRunner


class StartProjectRequest(StrictModel):
    news_id: str | None = Field(default=None,pattern="^[a-f0-9]{20}$")
    prompt: str = Field(min_length=1, max_length=1000)
    models: dict[Role, ModelSetting] | None = None


class ConfirmProjectRequest(StrictModel):
    candidate_id: str = Field(min_length=1, max_length=120)
    selected_idea: str | None = Field(default=None, max_length=300)
    target_customer: str | None = Field(default=None, max_length=300)
    budget_krw: int | None = Field(default=None, ge=0)
    models: dict[Role, ModelSetting] | None = None


TASK_KEYS = set(TASK_ORDER)


def _validate_model_settings(settings: dict[str, ModelSetting] | None) -> None:
    if not settings:
        return
    for role, setting in settings.items():
        if role not in ("research", "strategy", "finance", "marketing"):
            raise HTTPException(status_code=422, detail=f"지원하지 않는 role: {role}")
        if setting.model_id not in MODEL_IDS:
            raise HTTPException(status_code=422, detail=f"지원하지 않는 model_id: {setting.model_id}")
        if (
            setting.reasoning_effort is not None
            and setting.reasoning_effort not in EFFORTS_BY_MODEL[setting.model_id]
        ):
            raise HTTPException(
                status_code=422,
                detail=f"{setting.model_id}에서 지원하지 않는 reasoning_effort입니다.",
            )


def create_app(
    *,
    handlers: dict[str, StageHandler] | None = None,
    db_path: str | os.PathLike[str] | None = None,
) -> FastAPI:
    database = Database(db_path or os.getenv("AI_OFFICE_DB_PATH", DEFAULT_DATABASE_PATH))
    runner = WorkflowRunner(database, handlers or build_demo_handlers())
    repository = ProjectRepository(database)

    app = FastAPI(
        title="AI OFFICE Backend",
        version="0.2.0",
        description="2번 담당 공통 REST API, SQLite 저장소, 순차 업무 실행기",
    )
    app.state.database = database
    app.state.runner = runner
    app.state.repository = repository

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": getattr(app.state,"mode","demo")}

    @app.get("/models")
    def models() -> dict[str, object]:
        return {
            "models": [
                {**item, "availability": "verify_in_account"}
                for item in MODEL_CATALOG
            ],
            "default_model_id": "gpt-6-luna",
            "mode": getattr(app.state,"mode","demo"),
            "roles": ["research", "strategy", "finance", "marketing"],
        }

    @app.post("/projects", status_code=status.HTTP_202_ACCEPTED)
    def create_project(
        request: StartProjectRequest,
        background_tasks: BackgroundTasks,
    ) -> dict[str, str]:
        _validate_model_settings(request.models)
        if not request.prompt.strip():
            raise HTTPException(422, "사업 주제를 입력하세요.")
        article=app.state.pick_news(request.news_id) if request.news_id else None
        created = runner.create_project(request.prompt.strip(), request.models,article)
        background_tasks.add_task(runner.run_project, created["project_id"])
        return created

    @app.post("/projects/{project_id}/confirm", status_code=status.HTTP_202_ACCEPTED)
    def confirm_project(
        project_id: str,
        request: ConfirmProjectRequest,
        background_tasks: BackgroundTasks,
    ) -> dict[str, str]:
        _validate_model_settings(request.models)
        try:
            confirmed = runner.confirm_project(
                project_id=project_id,
                candidate_id=request.candidate_id,
                selected_idea=request.selected_idea,
                target_customer=request.target_customer,
                budget_krw=request.budget_krw,
                model_settings=request.models,
            )
        except LookupError as error:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.") from error
        except ValueError as error:
            reason = str(error)
            if reason == "candidate_not_found":
                raise HTTPException(status_code=422, detail="탐색 결과에 없는 candidate_id입니다.") from error
            if reason == "project_not_awaiting_confirmation":
                raise HTTPException(status_code=409, detail="후보 확인 대기 상태의 프로젝트가 아닙니다.") from error
            raise HTTPException(status_code=409, detail="후보 결과를 찾을 수 없습니다.") from error
        background_tasks.add_task(runner.run_project, project_id)
        return confirmed

    @app.get("/projects")
    def list_projects(limit: int = Query(default=50, ge=1, le=100)) -> dict[str, object]:
        return {"projects": repository.list_projects(limit)}

    @app.get("/projects/{project_id}/status")
    def project_status(project_id: str) -> dict[str, object]:
        project = repository.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
        tasks = repository.list_tasks(project_id)
        completed = sum(task["status"] == "completed" for task in tasks)
        return {
            "project_id": project_id,
            "status": project["status"],
            "review_required": getattr(app.state, "pending", lambda _: False)(project_id),
            "progress": round(completed * 100 / len(TASK_ORDER)),
            "tasks": [
                {
                    "task_key": task["task_key"],
                    "status": task["status"],
                    "message": task["message"],
                    "model_id": task["model_id"],
                    "error": task["error"],
                }
                for task in tasks
            ],
        }

    @app.get("/projects/{project_id}/results/{task_key}")
    def get_result(project_id: str, task_key: str) -> dict[str, object]:
        if task_key not in TASK_KEYS:
            raise HTTPException(status_code=404, detail="지원하지 않는 task_key입니다.")
        project = repository.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
        task = next(
            (item for item in repository.list_tasks(project_id) if item["task_key"] == task_key),
            None,
        )
        if task is None or task["status"] != "completed":
            raise HTTPException(status_code=409, detail="아직 완료되지 않은 업무 결과입니다.")
        result = repository.get_result(project_id, task_key)
        if result is None:
            raise HTTPException(status_code=404, detail="저장된 결과를 찾을 수 없습니다.")
        return {
            "project_id": project_id,
            "task_key": task_key,
            "summary": result["summary"],
            "data": result["data"],
        }

    @app.get("/projects/{project_id}/events")
    def get_events(
        project_id: str,
        after_id: int = Query(default=0, ge=0),
        limit: int = Query(default=100, ge=1, le=100),
    ) -> dict[str, object]:
        if repository.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
        events = repository.list_events(project_id, after_id, limit)
        next_after_id = events[-1]["event_id"] if events else after_id
        return {
            "project_id": project_id,
            "events": events,
            "next_after_id": next_after_id,
        }

    @app.get("/projects/{project_id}/usage")
    def get_usage(project_id: str) -> dict[str, object]:
        if repository.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
        return repository.usage(project_id)

    return app

