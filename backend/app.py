"""FastAPI routes shared by Godot and the four Agent modules."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from filelock import FileLock
import json
import os
from threading import Event
from backend.desk import Terms, install
from datetime import datetime
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, status
from pydantic import Field, field_validator

from backend.shared.contracts import ModelSetting, Role, StrictModel
from backend.shared.database import Database, DEFAULT_DATABASE_PATH
from backend.shared.demo import build_demo_handlers
from backend.shared.models.catalog import EFFORTS_BY_MODEL, MODEL_CATALOG, MODEL_IDS
from backend.shared.repository import ProjectRepository, TASK_ORDER
from backend.shared.workflow.runner import StageHandler, WorkflowRunner


class StartProjectRequest(StrictModel):
    prompt: str = Field(min_length=1, max_length=1000)
    models: dict[Role, ModelSetting] | None = None

    @field_validator("prompt", mode="before")
    @classmethod
    def clean_prompt(cls, value):
        return value.strip() if isinstance(value, str) else value


class BriefRequest(StrictModel):
    ai_code: bool = False
    selected_idea: str = Field(min_length=1, max_length=300)


class ConfirmProjectRequest(StrictModel):
    ai_code: bool = False
    candidate_id: str = Field(min_length=1, max_length=120)
    selected_idea: str | None = Field(default=None, max_length=300)
    target_customer: str | None = Field(default=None, max_length=300)
    budget_krw: int | None = Field(default=None, strict=True, ge=0, le=999_999_999_999_999)
    models: dict[Role, ModelSetting] | None = None

    @field_validator("selected_idea", "target_customer", mode="before")
    @classmethod
    def normalize_text(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value


class FinanceApprovalRequest(StrictModel):
    terms: Terms | None = None
    choice: Literal["before", "final", "keep"]
    approval_version: int | None = Field(default=None, ge=1)


class FinanceActualRequest(StrictModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    customers: int = Field(strict=True, ge=0, le=999_999_999_999_999)
    sales: int = Field(strict=True, ge=0, le=999_999_999_999_999)
    fixed: int = Field(strict=True, ge=0, le=999_999_999_999_999)
    variable: int = Field(strict=True, ge=0, le=999_999_999_999_999)
    note: str = Field(default="", max_length=1000)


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
    live_mode: bool = False,
) -> FastAPI:
    database = Database(db_path or os.getenv("AI_OFFICE_DB_PATH", DEFAULT_DATABASE_PATH))
    runner = WorkflowRunner(database, handlers or build_demo_handlers())
    if live_mode:
        from backend.research.agent import ResearchAgent
        from backend.development.design import design
        if isinstance(getattr(runner.handlers["research"], "__self__", None),ResearchAgent):
            runner.designer = design
    repository = ProjectRepository(database)
    account_models: set[str] | None = None

    def available_models() -> set[str]:
        nonlocal account_models
        if not live_mode:
            return MODEL_IDS
        if account_models is None:
            try:
                from openai import OpenAI
                account_models = {model.id for model in OpenAI(timeout=10, max_retries=0).models.list()} & MODEL_IDS
            except Exception as error:
                raise HTTPException(status_code=503, detail="OpenAI 계정 모델 목록을 확인할 수 없습니다.") from error
        return account_models

    def validate_available(settings):
        _validate_model_settings(settings)
        ids = available_models()
        if not live_mode:
            return
        requested = settings or {}
        for role, setting in requested.items():
            if setting.model_id not in ids:
                raise HTTPException(status_code=422, detail=f"{role} 모델은 계정에서 사용할 수 없습니다: {setting.model_id}")

    @asynccontextmanager
    async def lifespan(application):
        from backend.agenda import monitor
        from backend.development.runtime import recover_deliveries, run_delivery

        # In-flight LIVE calls need a new confirmation. Queued requests are already approved.
        with FileLock(str(database.path) + ".lock", timeout=0, thread_local=False):
            mode = "LIVE" if live_mode else "DEMO"
            workflows = runner.recover_interrupted(mode)
            deliveries = recover_deliveries(database,mode)
            stop = asyncio.Event()
            stop_workflow = Event()
            jobs = [asyncio.create_task(monitor(database,stop))]
            jobs.extend(asyncio.create_task(asyncio.to_thread(runner.run_project,pid,stop_workflow))
                        for pid in workflows)
            jobs.extend(asyncio.create_task(asyncio.to_thread(run_delivery,database,pid,
                        background=True,designer=runner.designer,**options)) for pid,options in deliveries)
            try:
                child = getattr(application.state, "live_app", None)
                if child is None:
                    yield
                else:
                    async with child.router.lifespan_context(child):
                        yield
            finally:
                stop_workflow.set()
                stop.set()
                await asyncio.gather(*jobs,return_exceptions=True)

    app = FastAPI(
        lifespan=lifespan,
        title="AI OFFICE Backend",
        version="0.2.0",
        description="2번 담당 공통 REST API, SQLite 저장소, 순차 업무 실행기",
    )
    app.state.mode = "live" if live_mode else "demo"
    app.state.database = database
    app.state.runner = runner
    app.state.repository = repository

    @app.get("/", include_in_schema=False)
    def home():
        from pathlib import Path
        from fastapi.responses import FileResponse
        return FileResponse(Path(__file__).with_name("home.html"), headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'",
        })

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": "live" if live_mode else "demo"}

    @app.get("/models")
    def models() -> dict[str, object]:
        return {
            "models": [
                {**item, "availability": "available" if live_mode else "demo"}
                for item in MODEL_CATALOG if item["model_id"] in available_models()
            ],
            "live_path": "/live" if hasattr(app.state, "live_app") else None,
            "default_model_id": "gpt-6-luna",
            "roles": ["research", "strategy", "finance", "marketing"],
        }

    @app.post("/projects", status_code=status.HTTP_202_ACCEPTED)
    def create_project(
        request: StartProjectRequest,
        background_tasks: BackgroundTasks,
    ) -> dict[str, str]:
        validate_available(request.models)
        if live_mode and "gpt-6-luna" not in available_models() and any(role not in (request.models or {}) for role in ("research", "strategy", "finance", "marketing")):
            raise HTTPException(status_code=422, detail="Luna 기본 모델이 계정에서 사용할 수 없습니다. 모델을 명시적으로 선택하세요.")
        created = runner.create_project(request.prompt, request.models)
        from backend.commerce.store import ensure as ensure_shop, is_apparel
        with database.transaction() as db:
            db.execute("INSERT INTO office_notes VALUES (?, 'mode', ?)",
                       (created["project_id"], '"LIVE"' if live_mode else '"DEMO"'))
            if is_apparel(request.prompt):
                ensure_shop(db,created["project_id"],draft=True)
        background_tasks.add_task(runner.run_project, created["project_id"])
        return created

    @app.post("/projects/{project_id}/brief")
    def preview_delivery(project_id: str, request: BriefRequest):
        from backend.development.brief import contract
        mode_guard(project_id)
        if not repository.get_project(project_id):
            raise HTTPException(404, "프로젝트를 찾지 못했습니다.")
        return contract(request.selected_idea.strip(), live_mode, ai_code=request.ai_code)

    @app.post("/projects/{project_id}/confirm", status_code=status.HTTP_202_ACCEPTED)
    def confirm_project(
        project_id: str,
        request: ConfirmProjectRequest,
        background_tasks: BackgroundTasks,
    ) -> dict[str, str]:
        mode_guard(project_id)
        validate_available(request.models)
        if request.ai_code and not runner.designer:
            raise HTTPException(409,"AI 직접 개발은 LIVE에서 사용할 수 있습니다.")
        try:
            confirmed = runner.confirm_project(
                ai_code=request.ai_code,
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
            if reason == "project_awaiting_finance_approval":
                raise HTTPException(status_code=409, detail="재무 대안 승인 단계입니다.") from error
            raise HTTPException(status_code=409, detail="후보 결과를 찾을 수 없습니다.") from error
        background_tasks.add_task(runner.run_project, project_id)
        return confirmed

    @app.get("/projects/{project_id}/finance/review")
    def get_finance_review(project_id: str) -> dict[str, object]:
        if repository.get_project(project_id) is None:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
        review = repository.finance_review(project_id)
        if review is None:
            raise HTTPException(status_code=404, detail="재무 검토 자료가 없습니다.")
        return {"project_id": project_id, "flow": review}

    @app.post("/projects/{project_id}/finance/approve")
    def approve_finance(
        project_id: str,
        request: FinanceApprovalRequest,
        background_tasks: BackgroundTasks,
    ) -> dict[str, object]:
        mode_guard(project_id)
        if request.terms and (request.choice == "keep" or request.approval_version is None):
            raise HTTPException(422, "직접 조정 시 재무안과 버전을 선택하세요.")
        try:
            result = runner.approve_finance(project_id, request.choice, request.approval_version,
                                            request.terms.model_dump() if request.terms else None)
        except LookupError as error:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.") from error
        except ValueError as error:
            reason = str(error)
            if reason == "finance_plan_must_be_selected":
                detail = "처음에는 before 또는 final 재무안을 선택해야 합니다."
            elif reason == "invalid_finance_choice":
                detail = "choice는 before, final, keep 중 하나여야 합니다."
            else:
                detail = "현재 재무 승인 단계에서 처리할 수 없는 요청입니다."
            raise HTTPException(status_code=409, detail=detail) from error
        if result["resume"]:
            background_tasks.add_task(runner.run_project, project_id)
        return result

    @app.post("/projects/{project_id}/finance/actuals")
    def record_finance_actual(
        project_id: str,
        request: FinanceActualRequest,
    ) -> dict[str, object]:
        mode_guard(project_id)
        from backend.development.runtime import project_lock
        review_lock = project_lock(database, project_id)
        if not review_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail="다른 월 실적 재검토가 진행 중입니다.")
        try:
            datetime.strptime(request.month, "%Y-%m")
            snapshot = runner.finance_review_snapshot(project_id)
            from backend.finance.loop import Actual, error_record
            from backend.shared.integrations.member03 import review_after_actual

            if snapshot["actuals"] and request.month <= snapshot["actuals"][-1]["month"]:
                raise ValueError("actual_month_must_be_newer")
            actual = Actual.model_validate(request.model_dump())
            variance = error_record(snapshot["flow"]["approved"], actual)
            review, usage = review_after_actual(
                snapshot["flow"],
                [*snapshot["actuals"], variance],
                strategy_context=snapshot["strategy_context"],
            )
            return runner.save_finance_actual_review(
                project_id,
                month=request.month,
                actual_record=variance,
                review=review,
                expected_version=int(snapshot["flow"]["approval_version"]),
                usage=usage,
            )
        except LookupError as error:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.") from error
        except ValueError as error:
            reason = str(error)
            if reason == "project_not_completed":
                detail = "완료된 프로젝트에서 승인된 재무 예측이 있어야 실적을 입력할 수 있습니다."
            elif reason == "actual_month_must_be_newer":
                detail = "실적은 가장 최근에 저장한 달보다 뒤의 달만 추가할 수 있습니다."
            elif reason == "finance_review_version_conflict":
                detail = "재무 상태가 바뀌었습니다. 최신 결과를 다시 열고 입력해 주세요."
            else:
                detail = "승인된 재무안과 실적 입력 상태를 확인해 주세요."
            raise HTTPException(status_code=409, detail=detail) from error
        finally:
            review_lock.release()

    @app.get("/projects")
    def list_projects(limit: int = Query(default=50, ge=1, le=100)) -> dict[str, object]:
        return {"projects": repository.list_projects(limit)}

    @app.get("/projects/{project_id}/status")
    def project_status(project_id: str) -> dict[str, object]:
        project = repository.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="프로젝트를 찾을 수 없습니다.")
        tasks = repository.list_tasks(project_id)
        completed = sum(task["status"] == "completed" and task["task_key"] != "discover" for task in tasks)
        with database.connection() as db:
            mode = db.execute("SELECT json_extract(payload,'$') FROM office_notes WHERE project_id=? AND kind='mode'",(project_id,)).fetchone()
            query = db.execute("""SELECT json_extract(payload,'$.queries[#-1].query'),
                json_extract(payload,'$.queries[#-1].status') FROM office_notes
                JOIN tasks ON tasks.project_id=office_notes.project_id AND tasks.task_key=kind
                WHERE office_notes.project_id=? AND tasks.status='running'""",(project_id,)).fetchone()
            score = db.execute("SELECT json_extract(payload,'$.details.total') FROM office_notes WHERE project_id=? AND kind='strategy'",(project_id,)).fetchone()
            dev = db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='build'",(project_id,)).fetchone()
            has_shop = db.execute("SELECT 1 FROM shops WHERE id=?",(project_id,)).fetchone() is not None
        build=json.loads(dev[0]) if dev else {}
        if has_shop:
            build["commerce"]=True
        delivery=build.get("status","waiting")
        if project["status"]=="completed" and delivery=="unsupported":
            delivery="report_only"
        elif delivery=="completed":
            delivery="verified"
        display_status = project["status"]
        awaiting_action = None
        if display_status == "awaiting_confirmation":
            finance_review = repository.finance_review(project_id)
            if finance_review and finance_review.get("approval_required"):
                display_status = "awaiting_finance_approval"
                awaiting_action = "finance_approval"
            else:
                awaiting_action = "candidate_confirmation"
        return {
            "project_id": project_id,
            "title": project["selected_idea"] or project["prompt"],
            "status": display_status,
            "assessment": score[0] if score else None,
            "development": build,
            "delivery_status": delivery,
            "project_mode": mode[0] if mode else "기록 없음",
            "searching": query[0] if query and query[1] == "검색 중" else None,
            "awaiting_action": awaiting_action,
            "progress": completed * 20,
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

    from backend.development.runtime import install as install_development
    install_development(app,database)
    from backend.operations import install as install_operations
    install_operations(app,database,project_status)
    from backend.marketing.performance import install as install_performance
    install_performance(app,database)
    mode_guard = install(app, database, repository, runner, project_status, live_mode)
    from backend.shorts import install as install_shorts
    install_shorts(app, database, repository, mode_guard, live_mode)
    from backend.commerce.api import install as install_commerce
    install_commerce(app,database)
    from backend.agenda import install as install_agenda
    install_agenda(app,database,project_status)
    return app

