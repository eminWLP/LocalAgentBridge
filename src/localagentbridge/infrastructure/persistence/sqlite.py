"""SQLite + FTS5 repository for tasks, workspaces/vaults, and approvals."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from localagentbridge.application.egress_service import redact_secrets
from localagentbridge.domain.entities import (
    GateResult,
    RoutingDecision,
    TaskRecord,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import FileRiskClass, RiskLevel, TaskCategory, TaskStatus
from localagentbridge.ports.approval_repository import (
    ApprovalRecord,
    ApprovalStatus,
    ProposedFileChange,
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id TEXT PRIMARY KEY,
    root_path TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'workspace',
    read_only INTEGER NOT NULL DEFAULT 1,
    egress_mode TEXT NOT NULL DEFAULT 'metadata',
    allow_hardlinks INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    prompt TEXT NOT NULL,
    status TEXT NOT NULL,
    decision_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result_text TEXT,
    error_detail TEXT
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

CREATE TABLE IF NOT EXISTS approvals (
    task_id TEXT PRIMARY KEY,
    approval_id TEXT NOT NULL,
    nonce TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    workspace_root_hash TEXT NOT NULL,
    patch_sha256 TEXT NOT NULL,
    unified_diff TEXT NOT NULL,
    files_json TEXT NOT NULL,
    confirmation_phrase TEXT NOT NULL,
    operator_session_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    approved_at TEXT,
    consumed_at TEXT
);

CREATE TABLE IF NOT EXISTS used_nonces (
    nonce TEXT PRIMARY KEY,
    consumed_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def _format_fts5_query(raw: str) -> str:
    """Safely quote whitespace-separated terms for SQLite FTS5 MATCH."""
    tokens = [tok.replace('"', '""') for tok in raw.split() if tok.strip()]
    return " ".join(f'"{tok}"' for tok in tokens)


class SqliteTaskRepository:
    """SQLite-backed TaskRepository, Workspace store, and ApprovalRepository."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = str(db_path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self) -> None:
        with self._lock, self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(_SCHEMA_SQL)
            existing_cols = {
                str(r["name"]) for r in self._conn.execute("PRAGMA table_info(tasks)").fetchall()
            }
            if "result_text" not in existing_cols:
                self._conn.execute("ALTER TABLE tasks ADD COLUMN result_text TEXT")
            if "error_detail" not in existing_cols:
                self._conn.execute("ALTER TABLE tasks ADD COLUMN error_detail TEXT")
            for version in (1, 2, 3):
                self._conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)",
                    (version,),
                )

    def save_workspace(self, workspace: WorkspaceRecord, *, kind: str = "workspace") -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO workspaces(
                    workspace_id, root_path, kind, read_only, egress_mode, allow_hardlinks
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(workspace_id) DO UPDATE SET
                    root_path = excluded.root_path,
                    kind = excluded.kind,
                    read_only = excluded.read_only,
                    egress_mode = excluded.egress_mode,
                    allow_hardlinks = excluded.allow_hardlinks
                """,
                (
                    workspace.workspace_id,
                    workspace.root_path,
                    kind,
                    1 if workspace.read_only else 0,
                    workspace.egress_mode,
                    1 if workspace.allow_hardlinks else 0,
                ),
            )

    def get_workspace(
        self, workspace_id: str, *, kind: str | None = None
    ) -> WorkspaceRecord | None:
        if kind is not None:
            row = self._conn.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ? AND kind = ?",
                (workspace_id, kind),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
        return _row_to_workspace(row) if row is not None else None

    def list_workspaces(self, *, kind: str | None = None) -> list[WorkspaceRecord]:
        if kind is not None:
            rows = self._conn.execute(
                "SELECT * FROM workspaces WHERE kind = ? ORDER BY workspace_id",
                (kind,),
            ).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM workspaces ORDER BY workspace_id").fetchall()
        return [_row_to_workspace(r) for r in rows]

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
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO tasks(
                    task_id, workspace_id, prompt, status, decision_json,
                    created_at, result_text, error_detail
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    status = excluded.status,
                    decision_json = excluded.decision_json,
                    result_text = excluded.result_text,
                    error_detail = excluded.error_detail
                """,
                (
                    task.task_id,
                    task.workspace_id,
                    task.prompt,
                    task.status.value,
                    json.dumps(decision_payload),
                    task.created_at,
                    task.result_text,
                    task.error_detail,
                ),
            )

    def get(self, task_id: str) -> TaskRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            return _row_to_task(row) if row is not None else None

    def list_recent(self, limit: int = 20) -> list[TaskRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tasks ORDER BY rowid DESC LIMIT ?", (limit,)
            ).fetchall()
            return [_row_to_task(r) for r in rows]

    def search_fts(self, query: str, *, limit: int = 20) -> list[TaskRecord]:
        formatted = _format_fts5_query(query)
        if not formatted:
            return []
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT t.*
                FROM tasks t
                JOIN tasks_fts f ON t.rowid = f.rowid
                WHERE tasks_fts MATCH ?
                ORDER BY t.rowid DESC
                LIMIT ?
                """,
                (formatted, limit),
            ).fetchall()
            return [_row_to_task(r) for r in rows]

    def clear_history(self) -> int:
        with self._conn:
            cur = self._conn.execute("DELETE FROM tasks")
            return int(cur.rowcount)

    def prune_older_than(
        self,
        *,
        days: int = 90,
        now: datetime | None = None,
    ) -> dict[str, int]:
        """Delete task history and approval records older than *days* (PRD §7 D10)."""
        cutoff = ((now or datetime.now(UTC)) - timedelta(days=days)).isoformat()
        with self._conn:
            t_cur = self._conn.execute("DELETE FROM tasks WHERE created_at < ?", (cutoff,))
            a_cur = self._conn.execute("DELETE FROM approvals WHERE created_at < ?", (cutoff,))
            return {
                "pruned_tasks": int(t_cur.rowcount),
                "pruned_approvals": int(a_cur.rowcount),
            }

    def export_redacted(self, output_path: Path) -> Path:
        """Export metadata-only, secret-redacted backup JSON (exclusions/no raw diffs)."""
        workspaces = [
            {
                "workspace_id": w.workspace_id,
                "root_path": w.root_path,
                "read_only": w.read_only,
                "egress_mode": w.egress_mode,
            }
            for w in self.list_workspaces()
        ]
        tasks = [
            {
                "task_id": t.task_id,
                "workspace_id": t.workspace_id,
                "prompt": redact_secrets(t.prompt)[:500],
                "status": t.status.value,
                "category": t.decision.category.value,
                "reason_codes": list(t.decision.reason_codes),
                "created_at": t.created_at,
            }
            for t in self.list_recent(limit=1000)
        ]
        approvals = [
            {
                "task_id": a.task_id,
                "approval_id": a.approval_id,
                "workspace_id": a.workspace_id,
                "patch_sha256": a.patch_sha256,
                "status": a.status.value,
                "created_at": a.created_at.isoformat(),
                "expires_at": a.expires_at.isoformat(),
                "files": [
                    {"relative_path": f.relative_path, "risk_class": f.risk_class.value}
                    for f in a.files
                ],
            }
            for a in self.list_approvals(limit=1000)
        ]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(
                {
                    "exported_at": datetime.now(UTC).isoformat(),
                    "workspaces": workspaces,
                    "tasks": tasks,
                    "approvals": approvals,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return output_path

    def save_approval(self, record: ApprovalRecord) -> None:
        files_payload = [
            {
                "relative_path": f.relative_path,
                "risk_class": f.risk_class.value,
                "preimage_sha256": f.preimage_sha256,
                "proposed_content": f.proposed_content,
            }
            for f in record.files
        ]
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO approvals(
                    task_id, approval_id, nonce, workspace_id, workspace_root_hash,
                    patch_sha256, unified_diff, files_json, confirmation_phrase,
                    operator_session_id, status, created_at, expires_at,
                    approved_at, consumed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    status = excluded.status,
                    approved_at = excluded.approved_at,
                    consumed_at = excluded.consumed_at
                """,
                (
                    record.task_id,
                    record.approval_id,
                    record.nonce,
                    record.workspace_id,
                    record.workspace_root_hash,
                    record.patch_sha256,
                    record.unified_diff,
                    json.dumps(files_payload),
                    record.confirmation_phrase,
                    record.operator_session_id,
                    record.status.value,
                    record.created_at.isoformat(),
                    record.expires_at.isoformat(),
                    record.approved_at.isoformat() if record.approved_at else None,
                    record.consumed_at.isoformat() if record.consumed_at else None,
                ),
            )

    def get_approval(self, task_id: str) -> ApprovalRecord | None:
        row = self._conn.execute("SELECT * FROM approvals WHERE task_id = ?", (task_id,)).fetchone()
        return _row_to_approval(row) if row is not None else None

    def list_approvals(self, limit: int = 50) -> list[ApprovalRecord]:
        rows = self._conn.execute(
            "SELECT * FROM approvals ORDER BY rowid DESC LIMIT ?", (limit,)
        ).fetchall()
        return [_row_to_approval(r) for r in rows]

    def is_nonce_used(self, nonce: str) -> bool:
        row = self._conn.execute("SELECT 1 FROM used_nonces WHERE nonce = ?", (nonce,)).fetchone()
        return row is not None

    def mark_nonce_used(self, nonce: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR IGNORE INTO used_nonces(nonce) VALUES (?)", (nonce,))

    def close(self) -> None:
        self._conn.close()


def _row_to_workspace(row: sqlite3.Row) -> WorkspaceRecord:
    return WorkspaceRecord(
        workspace_id=str(row["workspace_id"]),
        root_path=str(row["root_path"]),
        read_only=bool(row["read_only"]),
        egress_mode=str(row["egress_mode"]),
        allow_hardlinks=bool(row["allow_hardlinks"]),
    )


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
        result_text=str(row["result_text"]) if row["result_text"] is not None else None,
        error_detail=str(row["error_detail"]) if row["error_detail"] is not None else None,
    )


def _row_to_approval(row: sqlite3.Row) -> ApprovalRecord:
    files = tuple(
        ProposedFileChange(
            relative_path=str(item["relative_path"]),
            risk_class=FileRiskClass(str(item["risk_class"])),
            preimage_sha256=str(item["preimage_sha256"]),
            proposed_content=str(item["proposed_content"]),
        )
        for item in json.loads(str(row["files_json"]))
    )
    return ApprovalRecord(
        task_id=str(row["task_id"]),
        approval_id=str(row["approval_id"]),
        nonce=str(row["nonce"]),
        workspace_id=str(row["workspace_id"]),
        workspace_root_hash=str(row["workspace_root_hash"]),
        patch_sha256=str(row["patch_sha256"]),
        unified_diff=str(row["unified_diff"]),
        files=files,
        confirmation_phrase=str(row["confirmation_phrase"]),
        operator_session_id=str(row["operator_session_id"]),
        status=ApprovalStatus(str(row["status"])),
        created_at=datetime.fromisoformat(str(row["created_at"])),
        expires_at=datetime.fromisoformat(str(row["expires_at"])),
        approved_at=(
            datetime.fromisoformat(str(row["approved_at"]))
            if row["approved_at"] is not None
            else None
        ),
        consumed_at=(
            datetime.fromisoformat(str(row["consumed_at"]))
            if row["consumed_at"] is not None
            else None
        ),
    )
