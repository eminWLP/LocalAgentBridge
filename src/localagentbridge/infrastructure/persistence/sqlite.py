"""SQLite + FTS5 TaskRepository implementation with migrations."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from localagentbridge.domain.entities import GateResult, RoutingDecision, TaskRecord
from localagentbridge.domain.enums import RiskLevel, TaskCategory, TaskStatus

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    prompt TEXT NOT NULL,
    status TEXT NOT NULL,
    decision_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS tasks_fts USING fts5(
    task_id UNINDEXED,
    prompt,
    content='tasks',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS tasks_ai AFTER INSERT ON tasks BEGIN
    INSERT INTO tasks_fts(rowid, task_id, prompt) VALUES (new.rowid, new.task_id, new.prompt);
END;

CREATE TRIGGER IF NOT EXISTS tasks_ad AFTER DELETE ON tasks BEGIN
    INSERT INTO tasks_fts(tasks_fts, rowid, task_id, prompt)
    VALUES ('delete', old.rowid, old.task_id, old.prompt);
END;
"""


class SqliteTaskRepository:
    """SQLite-backed TaskRepository with FTS5 search and clear-history."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(self._db_path)
        self._conn.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self) -> None:
        with self._conn:
            self._conn.executescript(_SCHEMA_SQL)
            self._conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (1)")

    def save(self, task: TaskRecord) -> None:
        decision_payload = {
            "category": task.decision.category.value,
            "reason_codes": list(task.decision.reason_codes),
            "gate_results": [
                {
                    "gate": g.gate,
                    "passed": g.passed,
                    "reason_code": g.reason_code,
                    "detail": g.detail,
                }
                for g in task.decision.gate_results
            ],
            "selected_provider": task.decision.selected_provider,
            "selected_model": task.decision.selected_model,
            "context_budget_tokens": task.decision.context_budget_tokens,
            "risk_class": task.decision.risk_class.value,
        }
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO tasks(task_id, workspace_id, prompt, status, decision_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    status = excluded.status,
                    decision_json = excluded.decision_json
                """,
                (
                    task.task_id,
                    task.workspace_id,
                    task.prompt,
                    task.status.value,
                    json.dumps(decision_payload),
                    task.created_at,
                ),
            )

    def get(self, task_id: str) -> TaskRecord | None:
        row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        return _row_to_task(row) if row is not None else None

    def list_recent(self, limit: int = 20) -> list[TaskRecord]:
        rows = self._conn.execute(
            "SELECT * FROM tasks ORDER BY rowid DESC LIMIT ?", (limit,)
        ).fetchall()
        return [_row_to_task(r) for r in rows]

    def search_fts(self, query: str, *, limit: int = 20) -> list[TaskRecord]:
        clean = query.strip()
        if not clean:
            return []
        rows = self._conn.execute(
            """
            SELECT t.*
            FROM tasks t
            JOIN tasks_fts f ON t.rowid = f.rowid
            WHERE tasks_fts MATCH ?
            ORDER BY t.rowid DESC
            LIMIT ?
            """,
            (clean, limit),
        ).fetchall()
        return [_row_to_task(r) for r in rows]

    def clear_history(self) -> int:
        with self._conn:
            cur = self._conn.execute("DELETE FROM tasks")
            return int(cur.rowcount)

    def close(self) -> None:
        self._conn.close()


def _row_to_task(row: sqlite3.Row) -> TaskRecord:
    raw = json.loads(str(row["decision_json"]))
    gates = tuple(
        GateResult(
            gate=str(g["gate"]),
            passed=bool(g["passed"]),
            reason_code=str(g["reason_code"]),
            detail=str(g.get("detail", "")),
        )
        for g in raw["gate_results"]
    )
    decision = RoutingDecision(
        category=TaskCategory(raw["category"]),
        reason_codes=tuple(str(r) for r in raw["reason_codes"]),
        gate_results=gates,
        selected_provider=raw["selected_provider"],
        selected_model=raw["selected_model"],
        context_budget_tokens=int(raw["context_budget_tokens"]),
        risk_class=RiskLevel(raw["risk_class"]),
    )
    return TaskRecord(
        task_id=str(row["task_id"]),
        workspace_id=str(row["workspace_id"]),
        prompt=str(row["prompt"]),
        status=TaskStatus(str(row["status"])),
        decision=decision,
        created_at=str(row["created_at"]),
    )
