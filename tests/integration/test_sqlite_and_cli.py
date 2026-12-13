from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from localagentbridge.application.routing import RoutingRequest, route_task
from localagentbridge.cli.app import main
from localagentbridge.domain.entities import (
    ProviderHealth,
    ResourceSnapshot,
    TaskRecord,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import ProviderKind, ProviderStatus, TaskStatus
from localagentbridge.infrastructure.logging.redaction import RedactionFilter
from localagentbridge.infrastructure.logging.setup import configure_logging
from localagentbridge.infrastructure.persistence.sqlite import SqliteTaskRepository


def test_sqlite_migrations_fts5_and_clear_history(tmp_path: Path) -> None:
    db_path = tmp_path / "lab.db"
    repo = SqliteTaskRepository(db_path)

    ws = WorkspaceRecord(workspace_id="w1", root_path=str(tmp_path))
    health = ProviderHealth(
        provider=ProviderKind.OLLAMA,
        status=ProviderStatus.HEALTHY,
        endpoint="http://127.0.0.1:11434",
    )
    decision = route_task(
        RoutingRequest(
            prompt="Analyze obsidian vault notes",
            workspace=ws,
            provider_health=health,
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
        )
    )
    task = TaskRecord(
        task_id="task-001",
        workspace_id="w1",
        prompt="Analyze obsidian vault notes",
        status=TaskStatus.ROUTED,
        decision=decision,
        created_at="2026-12-13T05:00:00Z",
    )
    repo.save(task)

    loaded = repo.get("task-001")
    assert loaded is not None
    assert loaded.prompt == "Analyze obsidian vault notes"
    assert len(repo.list_recent()) == 1

    fts_hits = repo.search_fts("obsidian")
    assert len(fts_hits) == 1
    assert fts_hits[0].task_id == "task-001"

    # Punctuated FTS5 queries must never raise sqlite3.OperationalError
    assert repo.search_fts("app.py") == []
    assert repo.search_fts("local-first") == []
    assert repo.search_fts('"quote"') == []

    assert repo.clear_history() == 1
    assert repo.get("task-001") is None
    repo.close()


def test_logging_redaction_filter_scrubs_secrets() -> None:
    flt = RedactionFilter()
    record = logging.LogRecord(
        name="localagentbridge",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Connected with token=%s",
        args=("ghp_1234567890123456789012345",),
        exc_info=None,
    )
    assert flt.filter(record) is True
    assert "ghp_1234567890123456789012345" not in str(record.args)
    assert "[REDACTED]" in str(record.args)

    logger = configure_logging("INFO")
    assert logger.name == "localagentbridge"


def test_cli_doctor_models_workspace(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["doctor"]) == 0
    doctor_out = json.loads(capsys.readouterr().out)
    assert doctor_out["egress_mode"] == "metadata"
    assert doctor_out["workspace_read_only"] is True

    assert main(["models", "status"]) == 0
    models_out = json.loads(capsys.readouterr().out)
    assert models_out["provider"] == "ollama"

    assert main(["workspace", "defaults"]) == 0
    ws_out = json.loads(capsys.readouterr().out)
    assert ws_out["read_only"] is True
