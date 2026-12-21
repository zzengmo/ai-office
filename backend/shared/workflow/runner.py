"""Single-project sequential workflow runner and SQLite write operations."""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any

from backend.shared.contracts import (
    AgentInput,
    AgentOutput,
    ModelSetting,
    StageExecution,
    StageFailure,
    UsageRecord,
    validate_agent_output,
)
from backend.shared.database import Database

StageHandler = Callable[[AgentInput], StageExecution | AgentOutput | dict[str, Any]]

TASK_ORDER = ("discover", "research", "strategy", "finance", "marketing", "report")
ROLE_FOR_TASK = {
    "discover": "research",
    "research": "research",
    "strategy": "strategy",
    "finance": "finance",
    "marketing": "marketing",
    "report": None,
}
DEPENDENCIES = {
    "discover": (),
    "research": ("discover",),
    "strategy": ("research",),
    "finance": ("research", "strategy"),
    "marketing": ("research", "strategy", "finance"),
    "report": ("research", "strategy", "finance", "marketing"),
}
HANDOFF_TARGETS = {
    "research": ("strategy", "finance", "marketing"),
    "strategy": ("finance", "marketing"),
    "finance": ("marketing",),
    "marketing": ("report",),
}
DEFAULT_MODELS = {
    "research": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
    "strategy": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
    "finance": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
    "marketing": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _insert_event(
    connection: sqlite3.Connection,
    *,
    project_id: str,
    event_type: str,
    message: str,
    task_id: int | None = None,
    source_task_id: int | None = None,
    result_id: int | None = None,
    created_at: str,
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO handoff_events
            (project_id, event_type, task_id, source_task_id, result_id, message, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (project_id, event_type, task_id, source_task_id, result_id, message, created_at),
    )
    return int(cursor.lastrowid)


class WorkflowRunner:
    def __init__(
        self,
        database: Database,
        handlers: Mapping[str, StageHandler],
    ) -> None:
        missing = set(TASK_ORDER) - set(handlers)
        if missing:
            raise ValueError(f"Missing stage handlers: {', '.join(sorted(missing))}")
        self.database = database
        self.handlers = dict(handlers)

    def create_project(
        self,
        prompt: str,
        model_settings: Mapping[str, ModelSetting] | None = None,
        article: dict | None = None,
    ) -> dict[str, Any]:
        project_id = str(uuid.uuid4())
        now = utc_now()
        settings = dict(DEFAULT_MODELS)
        if model_settings:
            settings.update(model_settings)
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO projects
                    (project_id, prompt, status, created_at, updated_at)
                VALUES (?, ?, 'discovering', ?, ?)
                """,
                (project_id, prompt, now, now),
            )
            if article:
                connection.execute("INSERT INTO news_context VALUES(?,?)",(project_id,json.dumps(article,ensure_ascii=False)))
            connection.execute(
                """
                INSERT INTO tasks
                    (project_id, task_key, status, message, created_at, updated_at)
                VALUES (?, 'discover', 'queued', '아이디어 후보 탐색 대기', ?, ?)
                """,
                (project_id, now, now),
            )
            for role, setting in settings.items():
                connection.execute(
                    """
                    INSERT INTO model_settings
                        (project_id, role, model_id, reasoning_effort, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        role,
                        setting.model_id,
                        setting.reasoning_effort,
                        now,
                    ),
                )
        return {"project_id": project_id, "status": "discovering"}

    def confirm_project(
        self,
        project_id: str,
        candidate_id: str,
        selected_idea: str | None = None,
        target_customer: str | None = None,
        budget_krw: int | None = None,
        model_settings: Mapping[str, ModelSetting] | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        with self.database.transaction() as connection:
            project = connection.execute(
                "SELECT * FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if project is None:
                raise LookupError("project_not_found")
            if project["status"] != "awaiting_confirmation":
                raise ValueError("project_not_awaiting_confirmation")
            discovery = connection.execute(
                """
                SELECT results.data_json
                FROM results
                JOIN tasks ON tasks.task_id = results.task_id
                WHERE tasks.project_id = ? AND tasks.task_key = 'discover'
                """,
                (project_id,),
            ).fetchone()
            if discovery is None:
                raise ValueError("discovery_result_not_found")
            discovery_data = json.loads(discovery["data_json"])
            candidate = next(
                (
                    item
                    for item in discovery_data.get("candidates", [])
                    if item.get("candidate_id") == candidate_id
                ),
                None,
            )
            if candidate is None:
                raise ValueError("candidate_not_found")

            final_idea = selected_idea or candidate["title"]
            final_customer = target_customer or candidate["target_customer"]
            connection.execute(
                """
                UPDATE projects
                SET selected_candidate_id = ?, selected_idea = ?,
                    target_customer = ?, budget_krw = ?, status = 'queued',
                    updated_at = ?
                WHERE project_id = ?
                """,
                (
                    candidate_id,
                    final_idea,
                    final_customer,
                    budget_krw,
                    now,
                    project_id,
                ),
            )
            for task_key in TASK_ORDER[1:]:
                connection.execute(
                    """
                    INSERT INTO tasks
                        (project_id, task_key, status, message, created_at, updated_at)
                    VALUES (?, ?, 'queued', '실행 대기', ?, ?)
                    """,
                    (project_id, task_key, now, now),
                )
            discovery_link = connection.execute(
                """
                SELECT tasks.task_id, results.result_id
                FROM tasks
                JOIN results ON results.task_id = tasks.task_id
                WHERE tasks.project_id = ? AND tasks.task_key = 'discover'
                """,
                (project_id,),
            ).fetchone()
            research_task = connection.execute(
                """
                SELECT task_id FROM tasks
                WHERE project_id = ? AND task_key = 'research'
                """,
                (project_id,),
            ).fetchone()
            if discovery_link and research_task:
                _insert_event(
                    connection,
                    project_id=project_id,
                    event_type="handoff",
                    task_id=int(research_task["task_id"]),
                    source_task_id=int(discovery_link["task_id"]),
                    result_id=int(discovery_link["result_id"]),
                    message="사용자가 후보를 확정해 discover 결과를 research 담당자에게 전달했습니다.",
                    created_at=now,
                )
            if model_settings:
                for role, setting in model_settings.items():
                    connection.execute(
                        """
                        INSERT INTO model_settings
                            (project_id, role, model_id, reasoning_effort, updated_at)
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(project_id, role) DO UPDATE SET
                            model_id = excluded.model_id,
                            reasoning_effort = excluded.reasoning_effort,
                            updated_at = excluded.updated_at
                        """,
                        (
                            project_id,
                            role,
                            setting.model_id,
                            setting.reasoning_effort,
                            now,
                        ),
                    )
        return {
            "project_id": project_id,
            "status": "queued",
            "selected_idea": final_idea,
        }

    def run_project(self, project_id: str) -> None:
        """Run eligible tasks serially; discovery pauses for user confirmation."""
        while True:
            claimed = self._claim_next_task(project_id)
            if claimed is None:
                return
            task_id, task_key, agent_input = claimed
            try:
                raw_execution = self.handlers[task_key](agent_input)
                if isinstance(raw_execution, StageExecution):
                    execution = raw_execution
                else:
                    execution = StageExecution(output=raw_execution)
                output = validate_agent_output(task_key, execution.output)
                self._validate_downstream_source_ids(
                    output.data,
                    agent_input.previous_results,
                )
                self._save_success(
                    project_id=project_id,
                    task_id=task_id,
                    task_key=task_key,
                    output=output,
                    usage=execution.usage,
                )
            except StageFailure as error:
                self._save_failure(
                    project_id=project_id,
                    task_id=task_id,
                    task_key=task_key,
                    message=str(error),
                    usage=error.usage,
                )
                return
            except Exception as error:
                self._save_failure(
                    project_id=project_id,
                    task_id=task_id,
                    task_key=task_key,
                    message=f"{type(error).__name__}: {error}",
                )
                return
            if task_key == "discover":
                return

    @staticmethod
    def _validate_downstream_source_ids(
        data: dict[str, Any],
        previous_results: dict[str, dict[str, Any]],
    ) -> None:
        claimed_ids = data.get("source_ids", [])
        if not claimed_ids:
            return
        available: set[str] = set()
        for previous in previous_results.values():
            for source in previous.get("data", {}).get("sources", []):
                if isinstance(source, dict) and source.get("source_id"):
                    available.add(str(source["source_id"]))
        missing = set(claimed_ids) - available
        if missing:
            raise ValueError(
                "결과가 이전 research의 출처에 없는 ID를 사용했습니다: "
                + ", ".join(sorted(missing))
            )

    def _claim_next_task(
        self,
        project_id: str,
    ) -> tuple[int, str, AgentInput] | None:
        now = utc_now()
        with self.database.transaction() as connection:
            project = connection.execute(
                "SELECT * FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if project is None or project["status"] in ("completed", "failed"):
                return None
            if project["status"] == "awaiting_confirmation":
                return None
            rows = connection.execute(
                "SELECT * FROM tasks WHERE project_id = ?",
                (project_id,),
            ).fetchall()
            task_by_key = {row["task_key"]: row for row in rows}
            if any(row["status"] == "running" for row in rows):
                return None

            selected = None
            for task_key in TASK_ORDER:
                row = task_by_key.get(task_key)
                if row is None or row["status"] != "queued":
                    continue
                required = DEPENDENCIES[task_key]
                if all(
                    task_by_key.get(dependency)
                    and task_by_key[dependency]["status"] == "completed"
                    for dependency in required
                ):
                    selected = row
                    break
            if selected is None:
                return None

            task_key = selected["task_key"]
            if task_key == "marketing" and getattr(self, "approval_required", False):
                session = connection.execute("SELECT state FROM sessions WHERE id=?", (project_id,)).fetchone()
                if not session or not json.loads(session["state"]).get("approved"):
                    return None
            role = ROLE_FOR_TASK[task_key]
            setting = None
            if role:
                setting = connection.execute(
                    """
                    SELECT model_id, reasoning_effort
                    FROM model_settings
                    WHERE project_id = ? AND role = ?
                    """,
                    (project_id, role),
                ).fetchone()
            model_id = setting["model_id"] if setting else "none"
            reasoning_effort = setting["reasoning_effort"] if setting else None
            connection.execute(
                """
                UPDATE tasks
                SET status = 'running', message = ?, model_id = ?,
                    reasoning_effort = ?, started_at = COALESCE(started_at, ?),
                    updated_at = ?
                WHERE task_id = ? AND status = 'queued'
                """,
                (
                    "업무 처리 중",
                    model_id,
                    reasoning_effort,
                    now,
                    now,
                    selected["task_id"],
                ),
            )
            project_status = "discovering" if task_key == "discover" else "running"
            connection.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE project_id = ?",
                (project_status, now, project_id),
            )
            _insert_event(
                connection,
                project_id=project_id,
                event_type="task_started",
                task_id=int(selected["task_id"]),
                message=f"{task_key} 업무를 시작했습니다.",
                created_at=now,
            )
            previous_rows = connection.execute(
                """
                SELECT tasks.task_key, results.summary, results.data_json
                FROM results
                JOIN tasks ON tasks.task_id = results.task_id
                WHERE tasks.project_id = ?
                """,
                (project_id,),
            ).fetchall()
            previous_results = {
                row["task_key"]: {
                    "summary": row["summary"],
                    "data": json.loads(row["data_json"]),
                }
                for row in previous_rows
            }
            agent_input = AgentInput(
                project_id=project_id,
                task_key=task_key,
                input={
                    "prompt": project["prompt"],
                    "selected_candidate_id": project["selected_candidate_id"],
                    "selected_idea": project["selected_idea"],
                    "target_customer": project["target_customer"],
                    "budget_krw": project["budget_krw"],
                },
                previous_results=previous_results,
                model_id=model_id,
                reasoning_effort=reasoning_effort,
            )
            return int(selected["task_id"]), task_key, agent_input

    def _save_success(
        self,
        *,
        project_id: str,
        task_id: int,
        task_key: str,
        output: AgentOutput,
        usage: tuple[UsageRecord, ...],
    ) -> None:
        now = utc_now()
        data_json = json.dumps(output.data, ensure_ascii=False, separators=(",", ":"))
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                INSERT INTO results (task_id, summary, data_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (task_id, output.summary, data_json, now),
            )
            result_id = int(cursor.lastrowid)
            connection.execute(
                """
                UPDATE tasks
                SET status = 'completed', message = '완료', error = NULL,
                    finished_at = ?, updated_at = ?
                WHERE task_id = ?
                """,
                (now, now, task_id),
            )
            _insert_event(
                connection,
                project_id=project_id,
                event_type="result_saved",
                task_id=task_id,
                result_id=result_id,
                message=f"{task_key} 결과를 SQLite에 저장했습니다.",
                created_at=now,
            )
            if task_key == "discover":
                connection.execute(
                    """
                    UPDATE projects
                    SET status = 'awaiting_confirmation', updated_at = ?
                    WHERE project_id = ?
                    """,
                    (now, project_id),
                )
            for record in usage:
                connection.execute(
                    """
                    INSERT INTO usage_logs
                        (task_id, model_id, status, input_tokens, output_tokens,
                         estimated_cost_usd, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        record.model_id,
                        record.status,
                        record.input_tokens,
                        record.output_tokens,
                        record.estimated_cost_usd,
                        now,
                    ),
                )
            for target_key in HANDOFF_TARGETS.get(task_key, ()):
                recipient = connection.execute(
                    """
                    SELECT task_id, status FROM tasks
                    WHERE project_id = ? AND task_key = ?
                    """,
                    (project_id, target_key),
                ).fetchone()
                if recipient and recipient["status"] == "queued":
                    _insert_event(
                        connection,
                        project_id=project_id,
                        event_type="handoff",
                        task_id=int(recipient["task_id"]),
                        source_task_id=task_id,
                        result_id=result_id,
                        message=f"{task_key} 결과를 {target_key} 담당자에게 전달했습니다.",
                        created_at=now,
                    )
            if task_key == "report":
                connection.execute(
                    """
                    UPDATE projects SET status = 'completed', updated_at = ?
                    WHERE project_id = ?
                    """,
                    (now, project_id),
                )
                _insert_event(
                    connection,
                    project_id=project_id,
                    event_type="project_completed",
                    task_id=task_id,
                    result_id=result_id,
                    message="최종 보고서를 저장하고 프로젝트를 완료했습니다.",
                    created_at=now,
                )

    def _save_failure(
        self,
        *,
        project_id: str,
        task_id: int,
        task_key: str,
        message: str,
        usage: tuple[UsageRecord, ...] = (),
    ) -> None:
        now = utc_now()
        import os,re
        for name in ("OPENAI_API_KEY","TAVILY_API_KEY"):
            secret=os.getenv(name)
            if secret: message=message.replace(secret,"[redacted]")
        safe_message=re.sub(r"(?:sk-|tvly-)[^\s,\x22]+","[redacted]",message)[:1000]
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE tasks
                SET status = 'failed', message = '업무 실패', error = ?,
                    finished_at = ?, updated_at = ?
                WHERE task_id = ?
                """,
                (safe_message, now, now, task_id),
            )
            connection.execute(
                """
                UPDATE tasks
                SET status = 'skipped', message = '선행 업무 실패로 건너뜀',
                    finished_at = ?, updated_at = ?
                WHERE project_id = ? AND status = 'queued'
                """,
                (now, now, project_id),
            )
            connection.execute(
                "UPDATE projects SET status = 'failed', updated_at = ? WHERE project_id = ?",
                (now, project_id),
            )
            _insert_event(
                connection,
                project_id=project_id,
                event_type="task_failed",
                task_id=task_id,
                message=f"{task_key} 업무 실패: {safe_message}",
                created_at=now,
            )
            for record in usage:
                connection.execute(
                    """
                    INSERT INTO usage_logs
                        (task_id, model_id, status, input_tokens, output_tokens,
                         estimated_cost_usd, created_at)
                    VALUES (?, ?, 'failed', ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        record.model_id,
                        record.input_tokens,
                        record.output_tokens,
                        record.estimated_cost_usd,
                        now,
                    ),
                )

