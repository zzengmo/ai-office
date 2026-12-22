"""Single-project sequential workflow runner and SQLite write operations."""

from __future__ import annotations

import json
import os
import re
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
    FinanceFlow,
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
DEFAULT_MODELS = {
    "research": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
    "strategy": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
    "finance": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
    "marketing": ModelSetting(model_id="gpt-6-luna", reasoning_effort="low"),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _finance_flow(connection, project_id):
    row = connection.execute("SELECT state_json FROM finance_reviews WHERE project_id = ?", (project_id,)).fetchone()
    return json.loads(row["state_json"]) if row else None


def _store_finance_flow(connection, project_id, flow, now):
    validated = FinanceFlow.model_validate(flow).model_dump(mode="json")
    connection.execute("""INSERT INTO finance_reviews(project_id, state_json, updated_at) VALUES (?, ?, ?)
        ON CONFLICT(project_id) DO UPDATE SET state_json = excluded.state_json, updated_at = excluded.updated_at""",
        (project_id, json.dumps(validated, ensure_ascii=False), now))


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
        self.designer = None

    def recover_interrupted(self, mode=None):
        """Recover work queued before shutdown and safe local interruptions."""
        with self.database.connection() as db:
            pending = db.execute("""
                SELECT p.project_id, t.task_id, t.task_key, t.status AS task_status,
                       json_extract(m.payload,'$') AS mode,
                       json_extract(r.payload,'$.task_id') AS replayed
                FROM projects p
                JOIN tasks t ON t.project_id=p.project_id
                LEFT JOIN office_notes m ON m.project_id=p.project_id AND m.kind='mode'
                LEFT JOIN office_notes r ON r.project_id=p.project_id AND r.kind='workflow_recovery'
                WHERE p.status IN ('running','discovering','queued')
                  AND t.status IN ('running','queued')
                ORDER BY t.status='running' DESC, t.task_id
            """).fetchall()
        recovered, scheduled = set(), []
        for row in pending:
            pid = row["project_id"]
            if pid in recovered:
                continue
            recovered.add(pid)
            if mode and row["mode"] and row["mode"]!=mode:
                continue
            if row["mode"] in ("LIVE","DEMO") and row["task_status"]=="queued":
                scheduled.append(pid)
                continue
            if row["mode"]=="DEMO" and row["task_id"]!=row["replayed"]:
                with self.database.transaction() as db:
                    db.execute("UPDATE tasks SET status='queued', started_at=NULL, message='마지막 단계 이어서 실행' WHERE task_id=?",
                               (row["task_id"],))
                    db.execute("UPDATE projects SET status='queued' WHERE project_id=?",(pid,))
                    db.execute("INSERT OR REPLACE INTO office_notes VALUES(?, 'workflow_recovery', ?)",
                               (pid,json.dumps(dict(task_id=row["task_id"]))))
                scheduled.append(pid)
            else:
                self._save_failure(project_id=pid,task_id=row["task_id"],task_key=row["task_key"],
                    message="서버가 종료되어 중단됐습니다. 완료 기록을 유지하고 이 단계부터 이어갈 수 있습니다.")
        return scheduled

    def _validate_input(self, item):
        if not item.input["prompt"].strip() or not item.project_id:
            raise ValueError("프로젝트 질문이 필요합니다.")
        if item.task_key != "discover" and not (item.input["selected_idea"] or "").strip():
            raise ValueError("확정된 사업 주제가 필요합니다.")
        for key in DEPENDENCIES[item.task_key]:
            result = validate_agent_output(key, item.previous_results[key])
            item.previous_results[key] = result.model_dump(mode="json")
        if item.task_key in ("marketing", "report"):
            finance = item.previous_results["finance"]["data"]
            price = item.previous_results["strategy"]["data"]["pricing_assumptions"]
            if any(price[key] != finance[key] for key in ("price_krw", "monthly_customers")):
                raise ValueError("전략 단가·고객 수가 승인 재무안과 일치하지 않습니다.")
        if ROLE_FOR_TASK[item.task_key] and not item.model_id:
            raise ValueError("담당 모델을 지정하세요.")
        if item.model_id:
            from backend.shared.repository import ProjectRepository
            totals = ProjectRepository(self.database).usage(item.project_id)["total"]
            for env, metric in [("AI_OFFICE_MAX_CALLS", "call_count"),
                                ("AI_OFFICE_MAX_USD", "estimated_cost_usd")]:
                if not os.getenv(env):
                    continue
                if metric == "estimated_cost_usd" and totals["cost_incomplete"]:
                    raise ValueError("비용을 확인할 수 없습니다. 모델별 요율을 확인하세요.")
                if (totals[metric] or 0) >= float(os.environ[env]):
                    raise ValueError("프로젝트 사용 한도 도달 · " + env)

    def create_project(
        self,
        prompt: str,
        model_settings: Mapping[str, ModelSetting] | None = None,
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
        ai_code: bool = False,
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
            if project["selected_candidate_id"] is not None:
                raise ValueError("project_awaiting_finance_approval")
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
            from backend.development.brief import contract
            mode = connection.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='mode'", (project_id,)).fetchone()
            brief = contract(final_idea, bool(mode and json.loads(mode[0]) == "LIVE"),ai_code=ai_code)
            connection.execute("INSERT OR REPLACE INTO office_notes VALUES (?, 'brief', ?)",
                               (project_id, json.dumps(brief, ensure_ascii=False)))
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

    def approve_finance(self, project_id: str, choice: str, approval_version: int | None = None, terms=None) -> dict[str, Any]:
        """Save the user's finance choice and resume downstream tasks when needed."""
        if choice not in ("before", "final", "keep"):
            raise ValueError("invalid_finance_choice")
        now = utc_now()
        with self.database.transaction() as connection:
            project = connection.execute(
                "SELECT status FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if project is None:
                raise LookupError("project_not_found")
            if project["status"] != "awaiting_confirmation":
                raise ValueError("project_not_awaiting_finance_approval")
            result = connection.execute(
                """
                SELECT results.result_id, results.data_json, results.task_id
                FROM results JOIN tasks ON tasks.task_id = results.task_id
                WHERE tasks.project_id = ? AND tasks.task_key = 'finance'
                """,
                (project_id,),
            ).fetchone()
            if result is None:
                raise ValueError("finance_result_not_found")
            data = json.loads(result["data_json"])
            flow = _finance_flow(connection, project_id)
            if not isinstance(flow, dict) or not flow.get("approval_required"):
                raise ValueError("finance_approval_not_pending")
            if approval_version is not None and approval_version != flow["approval_version"]:
                raise ValueError("finance_review_version_conflict")
            review = flow.get("review", {})
            if choice == "keep":
                selected = flow.get("approved")
                if selected is None:
                    raise ValueError("finance_plan_must_be_selected")
            else:
                selected = review.get(choice)
                if not isinstance(selected, dict):
                    raise ValueError("finance_review_choice_not_found")

            from backend.finance.loop import export_pair

            if terms is not None:
                from backend.desk import revise
                selected = revise(flow, choice, terms)
                flow["state"]["budget"] = terms["budget"]
                connection.execute("UPDATE projects SET budget_krw=? WHERE project_id=?", (terms["budget"],project_id))
            base = flow["state"]["base"]
            pair = export_pair(base, selected)
            exported = pair["finance"]
            flow["approved"] = selected
            flow["approved_choice"] = choice
            flow["approval_required"] = False
            flow["approval_version"] = int(flow.get("approval_version", 1)) + 1
            flow["state"]["approved"] = selected
            data = exported["data"]
            _store_finance_flow(connection, project_id, flow, now)
            validated = validate_agent_output(
                "finance", AgentOutput(summary=exported["summary"], data=data)
            )
            data_json = json.dumps(
                validated.data, ensure_ascii=False, separators=(",", ":")
            )
            connection.execute(
                "UPDATE results SET summary = ?, data_json = ? WHERE result_id = ?",
                (exported["summary"], data_json, result["result_id"]),
            )
            strategy_output = pair["strategy"]
            strategy_validated = validate_agent_output("strategy", strategy_output)
            connection.execute(
                """UPDATE results SET summary = ?, data_json = ? WHERE task_id = (
                   SELECT task_id FROM tasks WHERE project_id = ? AND task_key = 'strategy')""",
                (strategy_validated.summary, json.dumps(strategy_validated.data, ensure_ascii=False), project_id),
            )
            connection.execute("UPDATE tasks SET message = '완료', updated_at = ? WHERE task_id = ?", (now, result["task_id"]))
            for role in ("strategy", "finance"):
                saved = connection.execute(
                    """SELECT tasks.task_id, results.result_id FROM tasks
                    JOIN results ON results.task_id = tasks.task_id
                    WHERE tasks.project_id = ? AND tasks.task_key = ?""", (project_id, role)
                ).fetchone()
                if saved:
                    _insert_event(
                        connection, project_id=project_id, event_type="result_saved",
                        task_id=saved["task_id"], result_id=saved["result_id"],
                        message=f"승인된 {role} 결과를 저장했습니다.", created_at=now,
                    )
            report = connection.execute(
                """
                SELECT task_id, status FROM tasks
                WHERE project_id = ? AND task_key = 'report'
                """,
                (project_id,),
            ).fetchone()
            resume = bool(report and report["status"] != "completed")
            # A founder editing a completed plan explicitly requests a new downstream run.
            # Keep the old result IDs for event FKs, but exclude stale rows from new inputs.
            if not resume and terms is not None:
                connection.execute("""UPDATE tasks SET status='queued', message='변경 조건 반영 대기',
                    error=NULL, started_at=NULL, finished_at=NULL, updated_at=?
                    WHERE project_id=? AND task_key IN ('marketing','report')""",(now,project_id))
                resume = True
            next_status = "queued" if resume else "completed"
            connection.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE project_id = ?",
                (next_status, now, project_id),
            )
            if not resume:
                # Keeping the approved forecast leaves the reviewed site and its edits valid.
                report_result = connection.execute(
                    """
                    SELECT results.result_id, results.data_json, tasks.task_id
                    FROM results JOIN tasks ON tasks.task_id = results.task_id
                    WHERE tasks.project_id = ? AND tasks.task_key = 'report'
                    """,
                    (project_id,),
                ).fetchone()
                if report_result:
                    report_data = json.loads(report_result["data_json"])
                    option = flow["approved"].get("option", {})
                    break_even = data.get("break_even_customers")
                    break_even_label = (
                        "산정 불가" if break_even is None else f"{break_even:,}명"
                    )
                    body = (
                        f"{option.get('name', '재무안')} · 월 매출 {data['revenue_krw']:,}원 · "
                        f"월 비용 {data['cost_krw']:,}원 · 월 손익 {data['profit_krw']:,}원 · "
                        f"손익분기 고객 {break_even_label}. "
                        "사용자가 입력한 월 실적을 반영해 다시 승인한 값입니다. 이전 마케팅 계획은 당시 승인안 기준이며 새 예산으로 집행하기 전에 재확인이 필요합니다."
                    )
                    heading = f"재무 승인 v{flow['approval_version']}"
                    report_data.setdefault("sections", []).append(
                        {"heading": heading, "body": body}
                    )
                    report_data["markdown"] = (
                        report_data.get("markdown", "")
                        + f"\n\n## {heading}\n{body}"
                    )
                    report_validated = validate_agent_output(
                        "report",
                        AgentOutput(
                            summary=f"기존 보고서에 {heading}을 반영했습니다.",
                            data=report_data,
                        ),
                    )
                    connection.execute(
                        "UPDATE results SET summary = ?, data_json = ? WHERE result_id = ?",
                        (
                            report_validated.summary,
                            json.dumps(
                                report_validated.data,
                                ensure_ascii=False,
                                separators=(",", ":"),
                            ),
                            report_result["result_id"],
                        ),
                    )
                    _insert_event(
                        connection,
                        project_id=project_id,
                        event_type="result_saved",
                        task_id=int(report_result["task_id"]),
                        result_id=int(report_result["result_id"]),
                        message=f"실적 재검토 결과를 최종 보고서에 추가했습니다: {heading}.",
                        created_at=now,
                    )
            return {
                "project_id": project_id,
                "status": next_status,
                "approved_choice": choice,
                "resume": resume,
            }

    def finance_review_snapshot(self, project_id: str) -> dict[str, Any]:
        """Return a completed project's approved finance state for actual review."""
        with self.database.connection() as connection:
            project = connection.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if project is None:
                raise LookupError("project_not_found")
            if project["status"] != "completed":
                raise ValueError("project_not_completed")
            result = connection.execute(
                """
                SELECT results.data_json FROM results
                JOIN tasks ON tasks.task_id = results.task_id
                WHERE tasks.project_id = ? AND tasks.task_key = 'finance'
                """,
                (project_id,),
            ).fetchone()
            if result is None:
                raise ValueError("finance_result_not_found")
            finance_data = json.loads(result["data_json"])
            flow = _finance_flow(connection, project_id)
            if not isinstance(flow, dict) or flow.get("approval_required"):
                raise ValueError("finance_approval_not_pending")
            rows = connection.execute(
                """
                SELECT body_json FROM finance_actuals
                WHERE project_id = ? ORDER BY month
                """,
                (project_id,),
            ).fetchall()
            previous = connection.execute(
                """
                SELECT tasks.task_key, results.summary, results.data_json
                FROM results JOIN tasks ON tasks.task_id = results.task_id
                WHERE tasks.project_id = ? AND tasks.task_key IN ('research', 'strategy')
                """,
                (project_id,),
            ).fetchall()
            settings = connection.execute(
                """
                SELECT role, model_id, reasoning_effort FROM model_settings
                WHERE project_id = ?
                """,
                (project_id,),
            ).fetchall()
        previous_results = {
            row["task_key"]: {
                "summary": row["summary"],
                "data": json.loads(row["data_json"]),
            }
            for row in previous
        }
        setting_by_role = {
            row["role"]: {
                "model_id": row["model_id"],
                "reasoning_effort": row["reasoning_effort"],
            }
            for row in settings
        }
        strategy_setting = setting_by_role["strategy"]
        return {
            "project_id": project_id,
            "flow": flow,
            "finance_data": finance_data,
            "actuals": [json.loads(row["body_json"]) for row in rows],
            "strategy_context": {
                "project_id": project_id,
                "input": {
                    "prompt": project["prompt"],
                    "selected_candidate_id": project["selected_candidate_id"],
                    "selected_idea": project["selected_idea"],
                    "target_customer": project["target_customer"],
                    "budget_krw": project["budget_krw"],
                    "model_settings": setting_by_role,
                },
                "previous_results": previous_results,
                "model_id": strategy_setting["model_id"],
                "reasoning_effort": strategy_setting["reasoning_effort"],
            },
        }

    def save_finance_actual_review(
        self,
        project_id: str,
        *,
        month: str,
        actual_record: dict[str, Any],
        review: dict[str, Any],
        expected_version: int,
        usage: tuple[UsageRecord, ...] = (),
    ) -> dict[str, Any]:
        now = utc_now()
        with self.database.transaction() as connection:
            project = connection.execute(
                "SELECT status FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if project is None:
                raise LookupError("project_not_found")
            if project["status"] != "completed":
                raise ValueError("project_not_completed")
            result = connection.execute(
                """
                SELECT results.result_id, results.task_id, results.data_json
                FROM results JOIN tasks ON tasks.task_id = results.task_id
                WHERE tasks.project_id = ? AND tasks.task_key = 'finance'
                """,
                (project_id,),
            ).fetchone()
            if result is None:
                raise ValueError("finance_result_not_found")
            data = json.loads(result["data_json"])
            flow = _finance_flow(connection, project_id)
            if (
                not isinstance(flow, dict)
                or flow.get("approval_required")
                or int(flow.get("approval_version", 0)) != expected_version
            ):
                raise ValueError("finance_review_version_conflict")
            latest = connection.execute(
                "SELECT MAX(month) AS month FROM finance_actuals WHERE project_id = ?",
                (project_id,),
            ).fetchone()["month"]
            if latest is not None and month <= latest:
                raise ValueError("actual_month_must_be_newer")
            connection.execute(
                """
                INSERT INTO finance_actuals (project_id, month, body_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    project_id,
                    month,
                    json.dumps(actual_record, ensure_ascii=False, separators=(",", ":")),
                    now,
                ),
            )
            for record in usage:
                connection.execute("""INSERT INTO usage_logs(task_id,model_id,status,call_count,input_tokens,output_tokens,estimated_cost_usd,created_at)
                    VALUES (?,?,?,?,?,?,?,?)""", (result["task_id"], record.model_id, record.status, record.call_count, record.input_tokens, record.output_tokens, record.estimated_cost_usd, now))
            actual_rows = connection.execute(
                "SELECT body_json FROM finance_actuals WHERE project_id = ? ORDER BY month",
                (project_id,),
            ).fetchall()
            flow["actuals"] = [json.loads(row["body_json"]) for row in actual_rows]
            flow["review"] = review
            flow["approval_required"] = True
            flow["approved_choice"] = None
            flow["approval_version"] = expected_version + 1
            flow["state"]["approved"] = flow["approved"]
            _store_finance_flow(connection, project_id, flow, now)
            validated = validate_agent_output(
                "finance",
                AgentOutput(
                    summary="월 실적과 승인 예측을 비교했습니다. 재무 검토 대기 중입니다.",
                    data=data,
                ),
            )
            connection.execute(
                "UPDATE results SET summary = ?, data_json = ? WHERE result_id = ?",
                (
                    "월 실적과 승인 예측을 비교했습니다. 재무 검토 대기 중입니다.",
                    json.dumps(validated.data, ensure_ascii=False, separators=(",", ":")),
                    result["result_id"],
                ),
            )
            connection.execute(
                "UPDATE projects SET status = 'awaiting_confirmation', updated_at = ? WHERE project_id = ?",
                (now, project_id),
            )
            _insert_event(
                connection,
                project_id=project_id,
                event_type="result_saved",
                task_id=int(result["task_id"]),
                result_id=int(result["result_id"]),
                message=f"{month} 재무 실적과 예측 차이를 저장하고 재검토했습니다.",
                created_at=now,
            )
            return {
                "project_id": project_id,
                "status": "awaiting_finance_approval",
                "month": month,
                "approval_version": flow["approval_version"],
            }

    def run_project(self, project_id: str, stop=None) -> None:
        """Run eligible tasks serially; discovery pauses for user confirmation."""
        while stop is None or not stop.is_set():
            claimed = self._claim_next_task(project_id)
            if claimed is None:
                return
            task_id, task_key, agent_input = claimed
            usage = ()
            try:
                self._validate_input(agent_input)
                from backend import trace
                with trace.recording(self.database, project_id, task_key,
                                     {k: agent_input.previous_results[k] for k in DEPENDENCIES[task_key]}):
                    raw_execution = self.handlers[task_key](agent_input)
                    usage = getattr(raw_execution, "usage", ())
                    if task_key in ("strategy", "marketing", "finance"):
                        result = getattr(raw_execution, "output", raw_execution)
                        trace.validate(result.data if hasattr(result, "data") else result["data"],
                                       agent_input.previous_results)
                        if task_key == "finance" and getattr(raw_execution,"finance_flow",None):
                            trace.validate(raw_execution.finance_flow["options"],agent_input.previous_results)
                if isinstance(raw_execution, StageExecution):
                    execution = raw_execution
                else:
                    execution = StageExecution(output=raw_execution)
                usage = execution.usage
                output = validate_agent_output(task_key, execution.output)
                self._validate_downstream_source_ids(
                    output.data,
                    agent_input.previous_results,
                )
                if task_key == "marketing":
                    finance_data = agent_input.previous_results["finance"]["data"]
                    allowance = sum(
                        item["amount_krw"] for item in finance_data["fixed_costs"]
                        if item["name"] == "marketing"
                    )
                    if output.data["monthly_budget_krw"] > allowance:
                        raise ValueError("승인 재무안의 월 마케팅 한도를 초과했습니다.")
                self._save_success(
                    project_id=project_id,
                    task_id=task_id,
                    task_key=task_key,
                    output=output,
                    usage=execution.usage,
                    finance_flow=execution.finance_flow,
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
                    usage=usage,
                )
                return
            if task_key == "discover":
                return
            if task_key == "report":
                if stop is not None and stop.is_set():
                    return
                from backend.development.runtime import run_delivery, saved_request
                with self.database.connection() as db:
                    options = saved_request(db,project_id)
                run_delivery(self.database, project_id, designer=self.designer, background=True, **options)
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
            model_id = setting["model_id"] if setting else None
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
            # A handoff is recorded when the receiving task reads its dependency.
            for dependency in DEPENDENCIES[task_key]:
                source = connection.execute(
                    """SELECT tasks.task_id, results.result_id
                    FROM tasks JOIN results ON tasks.task_id = results.task_id
                    WHERE tasks.project_id = ? AND tasks.task_key = ?""",
                    (project_id, dependency),
                ).fetchone()
                if source is not None:
                    _insert_event(
                        connection, project_id=project_id, event_type="handoff",
                        task_id=int(selected["task_id"]), source_task_id=int(source["task_id"]),
                        result_id=int(source["result_id"]),
                        message=f"{dependency} 결과를 {task_key} 담당자에게 전달했습니다.",
                        created_at=now,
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
                WHERE tasks.project_id = ? AND tasks.status='completed'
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
            if "finance" in previous_results:
                previous_results["finance"]["data"].pop("flow", None)
            agent_input = AgentInput(
                project_id=project_id,
                task_key=task_key,
                input={
                    "prompt": project["prompt"],
                    "selected_candidate_id": project["selected_candidate_id"],
                    "selected_idea": project["selected_idea"],
                    "target_customer": project["target_customer"],
                    "budget_krw": project["budget_krw"],
                    "model_settings": {
                        row["role"]: {
                            "model_id": row["model_id"],
                            "reasoning_effort": row["reasoning_effort"],
                        }
                        for row in connection.execute(
                            """
                            SELECT role, model_id, reasoning_effort
                            FROM model_settings WHERE project_id = ?
                            """,
                            (project_id,),
                        ).fetchall()
                    },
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
        finance_flow: dict[str, Any] | None = None,
    ) -> None:
        now = utc_now()
        data_json = json.dumps(output.data, ensure_ascii=False, separators=(",", ":"))
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                INSERT INTO results (task_id, summary, data_json, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET summary=excluded.summary,
                    data_json=excluded.data_json, created_at=excluded.created_at
                RETURNING result_id
                """,
                (task_id, output.summary, data_json, now),
            )
            result_id = int(cursor.fetchone()[0])
            if finance_flow is not None:
                _store_finance_flow(connection, project_id, finance_flow, now)
            needs_finance_approval = (
                task_key == "finance"
                and bool((finance_flow or {}).get("approval_required"))
            )
            connection.execute(
                """
                UPDATE tasks
                SET status = 'completed', message = ?, error = NULL,
                    finished_at = ?, updated_at = ?
                WHERE task_id = ?
                """,
                (
                    "재무 대안 승인 대기" if needs_finance_approval else "완료",
                    now,
                    now,
                    task_id,
                ),
            )
            connection.execute("DELETE FROM office_notes WHERE project_id=? AND kind='workflow_recovery'",(project_id,))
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
            elif needs_finance_approval:
                connection.execute(
                    """
                    UPDATE projects SET status = 'awaiting_confirmation', updated_at = ?
                    WHERE project_id = ?
                    """,
                    (now, project_id),
                )
            for record in usage:
                connection.execute(
                    """
                    INSERT INTO usage_logs
                        (task_id, model_id, status, call_count, input_tokens, output_tokens,
                         estimated_cost_usd, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        record.model_id,
                        record.status,
                        record.call_count,
                        record.input_tokens,
                        record.output_tokens,
                        record.estimated_cost_usd,
                        now,
                    ),
                )
            if task_key == "report":
                connection.execute(
                    """
                    UPDATE projects SET status = 'completed', updated_at = ?
                    WHERE project_id = ?
                    """,
                    (now, project_id),
                )
                from backend.development.runtime import current, note
                delivery = current(connection, project_id)
                note(connection, project_id, "build", dict(step=0, status="queued",
                     label="보고서 저장 · 제작 대기", version=delivery.get("version")))
                note(connection, project_id, "delivery_request", dict(
                     version=delivery.get("version",0),checkpoint_id=uuid.uuid4().hex))
                _insert_event(
                    connection,
                    project_id=project_id,
                    event_type="project_completed",
                    task_id=task_id,
                    result_id=result_id,
                    message="사업계획서를 저장했습니다. 결과물 제작 상태는 개발 화면에서 확인하세요.",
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
        safe_message = re.sub(r"sk-[A-Za-z0-9_-]+|tvly-[A-Za-z0-9_-]+", "[비공개]", message)
        safe_message = safe_message.split("input_value=")[0][:600]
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
                        (task_id, model_id, status, call_count, input_tokens, output_tokens,
                         estimated_cost_usd, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        record.model_id,
                        record.status,
                        record.call_count,
                        record.input_tokens,
                        record.output_tokens,
                        record.estimated_cost_usd,
                        now,
                    ),
                )

