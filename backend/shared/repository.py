"""Read-only project, result, event, and usage queries for the REST API."""

from __future__ import annotations

import json
from typing import Any

from backend.shared.database import Database


TASK_ORDER = ("discover", "research", "strategy", "finance", "marketing", "report")


class ProjectRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_projects(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT p.project_id, prompt, selected_idea, selected_candidate_id,
                       p.status, p.created_at, p.updated_at, EXISTS(SELECT 1 FROM shops WHERE id=p.project_id) AS has_shop,
                       CASE WHEN p.status != 'completed' THEN NULL
                            WHEN json_extract(d.payload,'$.status')='unsupported' THEN '제작 범위 조정 필요'
                            WHEN json_extract(r.payload,'$.status')='published'
                                 AND json_extract(r.payload,'$.digest')=json_extract(d.payload,'$.digest')
                                 AND json_extract(r.payload,'$.version')=json_extract(d.payload,'$.version') THEN '웹 공개 완료'
                            WHEN json_extract(d.payload,'$.verified')=1 AND json_extract(d.payload,'$.release')>=4 THEN '검수 통과 · 공개 전'
                            ELSE '보고서 완료 · 결과물 확인 필요'
                       END AS delivery_label
                FROM projects p
                LEFT JOIN office_notes d ON d.project_id=p.project_id AND d.kind='development'
                LEFT JOIN office_notes r ON r.project_id=p.project_id AND r.kind='release'
                ORDER BY p.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            items = [dict(row) for row in rows]
            for item in items:
                if item["status"] == "awaiting_confirmation" and item["selected_candidate_id"]:
                    finance = connection.execute(
                        """
                        SELECT state_json FROM finance_reviews WHERE project_id = ?
                        """,
                        (item["project_id"],),
                    ).fetchone()
                    if finance:
                        flow = json.loads(finance["state_json"])
                        if flow.get("approval_required"):
                            item["status"] = "awaiting_finance_approval"
                item.pop("selected_candidate_id", None)
        return items

    def finance_review(self, project_id: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute("SELECT state_json FROM finance_reviews WHERE project_id = ?", (project_id,)).fetchone()
        return json.loads(row["state_json"]) if row else None

    def list_tasks(self, project_id: str) -> list[dict[str, Any]]:
        with self.database.connection() as connection:
            rows = connection.execute(
                "SELECT * FROM tasks WHERE project_id = ?",
                (project_id,),
            ).fetchall()
        by_key = {row["task_key"]: dict(row) for row in rows}
        return [by_key[key] for key in TASK_ORDER if key in by_key]

    def get_result(self, project_id: str, task_key: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                """
                SELECT results.result_id, tasks.task_key, results.summary,
                       results.data_json, results.created_at
                FROM results
                JOIN tasks ON tasks.task_id = results.task_id
                WHERE tasks.project_id = ? AND tasks.task_key = ?
                """,
                (project_id, task_key),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["data"] = json.loads(item.pop("data_json"))
        if task_key == "strategy":
            p = item["data"].get("pricing_assumptions")
            if isinstance(p, list) and len(p) == 1:
                item["data"]["pricing_assumptions"] = p[0]
        if task_key == "finance":
            item["data"].pop("flow", None)
        return item

    def list_events(
        self,
        project_id: str,
        after_id: int = 0,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT events.event_id, events.event_type, events.message,
                       events.created_at, recipient.task_key,
                       source.task_key AS source_task_key, events.result_id
                FROM handoff_events AS events
                LEFT JOIN tasks AS recipient ON recipient.task_id = events.task_id
                LEFT JOIN tasks AS source ON source.task_id = events.source_task_id
                WHERE events.project_id = ? AND events.event_id > ?
                ORDER BY events.event_id ASC
                LIMIT ?
                """,
                (project_id, after_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def usage(self, project_id: str) -> dict[str, Any]:
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    CASE WHEN tasks.task_key = 'discover' THEN 'research'
                         ELSE tasks.task_key END AS role,
                    usage_logs.model_id,
                    SUM(usage_logs.call_count) AS call_count,
                    SUM(usage_logs.input_tokens) AS input_tokens,
                    SUM(usage_logs.output_tokens) AS output_tokens,
                    SUM(
                        CASE WHEN usage_logs.input_tokens IS NULL
                                   OR usage_logs.output_tokens IS NULL
                             THEN usage_logs.call_count ELSE 0 END
                    ) AS untracked_calls,
                    SUM(usage_logs.estimated_cost_usd) AS estimated_cost_usd,
                    CASE WHEN SUM(
                        CASE WHEN usage_logs.estimated_cost_usd IS NULL
                             THEN 1 ELSE 0 END
                    ) > 0 THEN 1 ELSE 0 END AS cost_incomplete
                FROM usage_logs
                JOIN tasks ON tasks.task_id = usage_logs.task_id
                WHERE tasks.project_id = ?
                GROUP BY role, usage_logs.model_id
                ORDER BY role, usage_logs.model_id
                """,
                (project_id,),
            ).fetchall()
        items = [dict(row) for row in rows]
        for item in items:
            item["cost_incomplete"] = bool(item["cost_incomplete"])
        def known_sum(key):
            values = [item[key] for item in items if item[key] is not None]
            return sum(values) if values or not items else None
        return {
            "project_id": project_id,
            "usage": items,
            "total": {
                "call_count": sum(item["call_count"] for item in items),
                "input_tokens": known_sum("input_tokens"),
                "output_tokens": known_sum("output_tokens"),
                "untracked_calls": sum(item["untracked_calls"] or 0 for item in items),
                "estimated_cost_usd": known_sum("estimated_cost_usd"),
                "cost_incomplete": any(item["cost_incomplete"] for item in items),
            },
        }

