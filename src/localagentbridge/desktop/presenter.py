"""Thin desktop presenter calling application services only (ARCHITECTURE §12)."""

from __future__ import annotations

from dataclasses import dataclass

from localagentbridge.application.approval_service import ApprovalRecord, ApprovalService
from localagentbridge.application.task_service import TaskService
from localagentbridge.domain.entities import ResourceSnapshot, TaskRecord
from localagentbridge.domain.enums import ProviderStatus
from localagentbridge.ports.task_repository import TaskRepository


@dataclass(frozen=True, slots=True)
class DesktopStatusView:
    """Read-only status summary rendered by the desktop UI."""

    provider_status: str
    ram_free_mb: int | str
    vram_free_mb: int | str
    recent_task_count: int


class DesktopPresenter:
    """Presentation-only coordinator for status, tasks, diffs, and approvals."""

    def __init__(
        self,
        *,
        task_service: TaskService,
        approval_service: ApprovalService,
        task_repository: TaskRepository | None = None,
    ) -> None:
        self._tasks = task_service
        self._approvals = approval_service
        self._repo = task_repository

    def recent_tasks(self, limit: int = 20) -> list[TaskRecord]:
        if self._repo is None:
            return []
        return self._repo.list_recent(limit=limit)

    def list_proposals(self, limit: int = 50) -> list[ApprovalRecord]:
        return self._approvals.list_proposals(limit=limit)

    def status_view(
        self,
        *,
        provider_status: ProviderStatus,
        resources: ResourceSnapshot,
    ) -> DesktopStatusView:
        recent = self.recent_tasks(limit=20)
        return DesktopStatusView(
            provider_status=provider_status.value,
            ram_free_mb=resources.ram_free_mb,
            vram_free_mb=resources.vram_free_mb,
            recent_task_count=len(recent),
        )

    def task_view(self, task_id: str) -> TaskRecord | None:
        return self._tasks.get(task_id)

    def proposal_view(self, task_id: str) -> ApprovalRecord:
        return self._approvals.get(task_id)

    def approve_proposal(
        self,
        task_id: str,
        *,
        patch_sha256: str,
        confirmation_input: str,
    ) -> ApprovalRecord:
        return self._approvals.approve(
            task_id,
            patch_sha256=patch_sha256,
            confirmation_input=confirmation_input,
        )

    def reject_proposal(self, task_id: str) -> ApprovalRecord:
        return self._approvals.reject(task_id)
