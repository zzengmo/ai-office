"""Short-lived SQLite connections and transaction helpers."""

from __future__ import annotations

import os
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "backend" / "data" / "ai_office.db"


class Database:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or os.getenv("AI_OFFICE_DB_PATH", DEFAULT_DATABASE_PATH)).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.path),
            timeout=10,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def initialize(self) -> None:
        schema_path = Path(__file__).with_name("schema.sql")
        schema = schema_path.read_text(encoding="utf-8")
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(schema)
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(usage_logs)")
            }
            if "call_count" not in columns:
                connection.execute(
                    "ALTER TABLE usage_logs ADD COLUMN call_count INTEGER NOT NULL DEFAULT 1 CHECK (call_count >= 1)"
                )
            connection.execute("BEGIN IMMEDIATE")
            try:
                for row in connection.execute("""SELECT results.result_id, tasks.project_id, results.data_json, results.created_at
                    FROM results JOIN tasks ON tasks.task_id = results.task_id
                    WHERE tasks.task_key = 'finance' AND json_type(results.data_json, '$.flow') = 'object'""").fetchall():
                    data = json.loads(row["data_json"])
                    flow = data.pop("flow")
                    connection.execute("INSERT OR IGNORE INTO finance_reviews VALUES (?,?,?)",
                        (row["project_id"], json.dumps(flow, ensure_ascii=False), row["created_at"]))
                    connection.execute("UPDATE results SET data_json = ? WHERE result_id = ?",
                        (json.dumps(data, ensure_ascii=False), row["result_id"]))
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        finally:
            connection.close()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

