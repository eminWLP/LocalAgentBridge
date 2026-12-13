from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from localagentbridge.application.approval_service import ApprovalService
from localagentbridge.application.routing import RoutingRequest, route_task
from localagentbridge.domain.entities import (
    ProviderHealth,
    ResourceSnapshot,
    TaskRecord,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import ProviderKind, ProviderStatus, TaskStatus
from localagentbridge.infrastructure.logging.setup import configure_logging
from localagentbridge.infrastructure.persistence.sqlite import SqliteTaskRepository


def test_logs_contain_no_secret_patterns(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "lab.log"
    logger = configure_logging("INFO", log_file=log_path)
    logger.info(
        "Auth token=ghp_1234567890123456789012345 url=https://admin:hunter2@example.com/api"
    )
    for handler in logger.handlers:
        handler.flush()

    text = log_path.read_text(encoding="utf-8")
    assert "ghp_1234567890123456789012345" not in text
    assert "hunter2" not in text
    assert "[REDACTED]" in text


def test_logs_contain_no_file_contents(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "lab_content.log"
    logger = configure_logging("INFO", log_file=log_path)
    logger.info(
        "tool=lab_inspect_workspace task_id=t1 status=completed egress_mode=metadata bytes=128"
    )
    for handler in logger.handlers:
        handler.flush()

    text = log_path.read_text(encoding="utf-8")
    assert "egress_mode=metadata" in text
    assert "PRIVATE_SOURCE_BODY" not in text
    for h in list(logger.handlers):
        if isinstance(h, logging.FileHandler):
            h.close()
            logger.removeHandler(h)


def test_retention_prune_and_redacted_export(tmp_path: Path) -> None:
    repo = SqliteTaskRepository(tmp_path / "lab.db")
    ws = WorkspaceRecord(workspace_id="w1", root_path=str(tmp_path))
    repo.save_workspace(ws)
    decision = route_task(
        RoutingRequest(
            prompt="Check api_key=supersecret999",
            workspace=ws,
            provider_health=ProviderHealth(
                ProviderKind.OLLAMA, ProviderStatus.HEALTHY, "http://127.0.0.1:11434"
            ),
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
        )
    )
    old_ts = (datetime.now(UTC) - timedelta(days=100)).isoformat()
    fresh_ts = datetime.now(UTC).isoformat()

    repo.save(TaskRecord("old-t", "w1", "old", TaskStatus.COMPLETED, decision, old_ts))
    repo.save(
        TaskRecord(
            "new-t", "w1", "Check api_key=supersecret999", TaskStatus.COMPLETED, decision, fresh_ts
        )
    )

    export_file = repo.export_redacted(tmp_path / "backup.json")
    exported = json.loads(export_file.read_text(encoding="utf-8"))
    assert "supersecret999" not in json.dumps(exported)

    pruned = repo.prune_older_than(days=90)
    assert pruned["pruned_tasks"] == 1
    assert repo.get("old-t") is None
    assert repo.get("new-t") is not None

    staging = tmp_path / "staging"
    staging.mkdir()
    old_stage = staging / "old.json"
    old_stage.write_text("{}", encoding="utf-8")
    old_epoch = (datetime.now(UTC) - timedelta(days=10)).timestamp()
    os.utime(old_stage, (old_epoch, old_epoch))

    approvals = ApprovalService(repository=repo, staging_dir=staging)
    assert approvals.prune_expired_staging(retention_days=7) == 1
    assert not old_stage.exists()
    repo.close()
