from __future__ import annotations

import json
import os
import time
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from localagentbridge.application.approval_service import ApprovalService, ApprovalStatus
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.bootstrap import build_desktop_presenter
from localagentbridge.config.settings import AppConfig
from localagentbridge.desktop.app import create_desktop_window
from localagentbridge.desktop.presenter import DesktopPresenter
from localagentbridge.domain.entities import ResourceSnapshot, WorkspaceRecord
from localagentbridge.domain.enums import ProviderStatus, TaskCategory, TaskStatus
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.infrastructure.persistence.sqlite import SqliteTaskRepository
from localagentbridge.infrastructure.providers.http_transport import HttpResponse
from localagentbridge.infrastructure.providers.ollama import OllamaProvider


class _DesktopMockTransport:
    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> HttpResponse:
        if url.endswith("/api/version"):
            return HttpResponse(200, json.dumps({"version": "0.5.4"}).encode("utf-8"))
        if url.endswith("/api/tags"):
            return HttpResponse(
                200,
                json.dumps({"models": [{"name": "qwen3:8b", "size": 100}]}).encode("utf-8"),
            )
        if url.endswith("/api/chat"):
            return HttpResponse(
                200,
                json.dumps(
                    {
                        "model": "qwen3:8b",
                        "message": {"role": "assistant", "content": "Desktop answer OK."},
                        "done": True,
                    }
                ).encode("utf-8"),
            )
        raise AssertionError(f"Unexpected call: {method} {url}")


def test_desktop_presenter_models_cancellation_and_propose(tmp_path: Path) -> None:
    (tmp_path / "doc.md").write_text("v1\n", encoding="utf-8")
    db_path = tmp_path / "lab.db"
    repo = SqliteTaskRepository(db_path)
    ws = WorkspaceRecord(workspace_id="w1", root_path=str(tmp_path), read_only=False)
    repo.save_workspace(ws, kind="workspace")

    presenter = build_desktop_presenter(
        AppConfig(default_model="qwen3:8b"),
        repo,
        provider=OllamaProvider(transport=_DesktopMockTransport()),
        db_path=db_path,
    )
    assert presenter.list_models() == ["qwen3:8b"]

    cancel = Event()
    cancel.set()
    cancelled = presenter.run_local_task(
        target_id="w1",
        kind="workspace",
        prompt="Should cancel",
        cancel_event=cancel,
    )
    assert cancelled.status == TaskStatus.FAILED
    assert cancelled.error_detail is not None and "cancelled" in cancelled.error_detail

    rec = presenter._approvals.propose(task_id="t-ui", workspace=ws, changes=[("doc.md", "v2\n")])
    approved = presenter.approve_proposal(
        "t-ui",
        patch_sha256=rec.patch_sha256,
        confirmation_input=rec.confirmation_phrase,
    )
    assert approved.status == ApprovalStatus.APPROVED
    repo.close()


def test_desktop_presenter_uses_application_services(tmp_path: Path) -> None:
    (tmp_path / "doc.md").write_text("v1\n", encoding="utf-8")
    ws_service = WorkspaceService(LocalWorkspaceReader())
    ws = ws_service.register("w1", str(tmp_path), read_only=False)
    approvals = ApprovalService()
    rec = approvals.propose(task_id="t-ui", workspace=ws, changes=[("doc.md", "v2\n")])

    presenter = DesktopPresenter(
        task_service=TaskService(),
        approval_service=approvals,
        workspace_service=ws_service,
    )
    status = presenter.status_view(
        provider_status=ProviderStatus.HEALTHY,
        resources=ResourceSnapshot(ram_free_mb=4096, vram_free_mb="unknown"),
    )
    assert status.provider_status == "healthy"
    assert presenter.proposal_view("t-ui").patch_sha256 == rec.patch_sha256
    assert (
        presenter.run_local_task(
            target_id="w1",
            kind="workspace",
            prompt="hi",
            category_hint=TaskCategory.LOCAL_READ_ONLY,
        ).decision.category
        == TaskCategory.HOST_AGENT_RECOMMENDED
    )


def test_pyside6_desktop_window_end_to_end_offscreen(tmp_path: Path) -> None:
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication

    ws_dir = tmp_path / "repo"
    ws_dir.mkdir()
    (ws_dir / "main.py").write_text("print('old')\n", encoding="utf-8")

    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / "Bridge.md").write_text(
        "---\ntitle: Bridge Note\n---\n[[Arch]] #desktop\n",
        encoding="utf-8",
    )

    db_path = tmp_path / "lab.db"
    repo = SqliteTaskRepository(db_path)
    ws = WorkspaceRecord("repo1", str(ws_dir), read_only=False, egress_mode="summary")
    repo.save_workspace(ws, kind="workspace")
    repo.save_workspace(
        WorkspaceRecord("notes", str(vault_dir), read_only=True, egress_mode="metadata"),
        kind="obsidian",
    )

    cfg = AppConfig(default_model="qwen3:8b")
    presenter = build_desktop_presenter(
        cfg,
        repo,
        provider=OllamaProvider(transport=_DesktopMockTransport()),
        db_path=db_path,
    )
    rec = presenter._approvals.propose(
        task_id="t-desk-1",
        workspace=ws,
        changes=[("main.py", "print('new')\n")],
    )

    app = QApplication.instance() or QApplication([])
    window = create_desktop_window(
        presenter,
        prompt_fn=lambda _t, _l: (rec.confirmation_phrase, True),
    )
    widgets = window._lab_widgets
    controller = widgets["controller"]

    assert widgets["target_combo"].count() == 2
    assert widgets["model_combo"].count() >= 1

    # Run a local AI query asynchronously on QThread and pump Qt events
    widgets["prompt_input"].setText("Summarize main.py")
    widgets["run_btn"].click()

    deadline = time.monotonic() + 5.0
    while controller.is_running and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()

    assert "Desktop answer OK." in widgets["ai_output"].toPlainText()

    # Search task history via FTS5
    widgets["search_box"].setText("main.py")
    widgets["search_btn"].click()
    assert widgets["task_list"].count() == 1

    # Approve and apply staged proposal via UI buttons
    widgets["prop_list"].setCurrentRow(0)
    assert rec.patch_sha256 in widgets["diff_view"].toPlainText()
    widgets["approve_btn"].click()
    assert presenter.proposal_view("t-desk-1").status == ApprovalStatus.APPROVED
    widgets["apply_btn"].click()
    assert presenter.proposal_view("t-desk-1").status == ApprovalStatus.CONSUMED
    assert (ws_dir / "main.py").read_text(encoding="utf-8") == "print('new')\n"

    window.close()
    repo.close()
