from __future__ import annotations

from pathlib import Path

from localagentbridge.application.approval_service import ApprovalService, ApprovalStatus
from localagentbridge.application.task_service import TaskService
from localagentbridge.desktop.presenter import DesktopPresenter
from localagentbridge.domain.entities import ResourceSnapshot, WorkspaceRecord
from localagentbridge.domain.enums import ProviderStatus


def test_desktop_presenter_uses_application_services(tmp_path: Path) -> None:
    (tmp_path / "doc.md").write_text("v1\n", encoding="utf-8")
    ws = WorkspaceRecord(workspace_id="w1", root_path=str(tmp_path), read_only=False)
    approvals = ApprovalService()
    rec = approvals.propose(task_id="t-ui", workspace=ws, changes=[("doc.md", "v2\n")])

    presenter = DesktopPresenter(task_service=TaskService(), approval_service=approvals)
    status = presenter.status_view(
        provider_status=ProviderStatus.HEALTHY,
        resources=ResourceSnapshot(ram_free_mb=4096, vram_free_mb="unknown"),
    )
    assert status.provider_status == "healthy"
    assert presenter.proposal_view("t-ui").patch_sha256 == rec.patch_sha256

    approved = presenter.approve_proposal(
        "t-ui",
        patch_sha256=rec.patch_sha256,
        confirmation_input=rec.confirmation_phrase,
    )
    assert approved.status == ApprovalStatus.APPROVED
