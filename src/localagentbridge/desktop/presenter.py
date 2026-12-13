"""Thin desktop presenter calling application services only (ARCHITECTURE §12)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from localagentbridge.application.approval_service import (
    ApprovalRecord,
    ApprovalService,
    parse_proposed_file_blocks,
)
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.vault_service import VaultService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.config.settings import AppConfig, default_config
from localagentbridge.domain.entities import (
    ProviderHealth,
    ResourceSnapshot,
    TaskRecord,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import ProviderKind, ProviderStatus, TaskCategory
from localagentbridge.domain.errors import LABError, ProviderError
from localagentbridge.ports.model_provider import ModelProvider
from localagentbridge.ports.task_repository import TaskRepository


@dataclass(frozen=True, slots=True)
class DesktopStatusView:
    """Read-only status summary rendered by the desktop UI."""

    provider_status: str
    provider_name: str
    provider_endpoint: str | None
    provider_version: str | None
    ram_free_mb: int | str
    vram_free_mb: int | str
    recent_task_count: int
    workspace_count: int
    vault_count: int


@dataclass(frozen=True, slots=True)
class DesktopTargetItem:
    """Registered workspace or Obsidian vault shown in the UI."""

    target_id: str
    kind: str  # "workspace" | "obsidian"
    record: WorkspaceRecord


class DesktopPresenter:
    """Presentation-only coordinator for status, tasks, local AI/vault queries, and approvals."""

    def __init__(
        self,
        *,
        task_service: TaskService,
        approval_service: ApprovalService,
        task_repository: TaskRepository | None = None,
        workspace_service: WorkspaceService | None = None,
        vault_service: VaultService | None = None,
        registered_vaults: list[WorkspaceRecord] | None = None,
        provider: ModelProvider | None = None,
        resource_collector: Callable[[], ResourceSnapshot] | None = None,
        config: AppConfig | None = None,
    ) -> None:
        self._tasks = task_service
        self._approvals = approval_service
        self._repo = task_repository
        self._ws = workspace_service
        self._vaults = vault_service
        self._vault_records = list(registered_vaults or [])
        self._provider = provider
        self._resource_collector = resource_collector or (lambda: ResourceSnapshot())
        self._config = config or default_config()

    @property
    def config(self) -> AppConfig:
        return self._config

    def probe_health(self) -> ProviderHealth:
        if self._provider is None:
            return ProviderHealth(
                provider=ProviderKind.OLLAMA,
                status=ProviderStatus.UNAVAILABLE,
                endpoint=self._config.ollama_base_url,
                detail="No provider configured.",
            )
        return self._provider.health()

    def list_models(self) -> list[str]:
        """Return available model IDs, falling back to configured default."""
        fallback = self._config.default_model or "qwen3:8b"
        if self._provider is None:
            return [fallback]
        try:
            models = [m.model_id for m in self._provider.list_models()]
            return models or [fallback]
        except ProviderError:
            return [fallback]

    def list_targets(self) -> list[DesktopTargetItem]:
        items: list[DesktopTargetItem] = []
        if self._ws is not None:
            for ws in self._ws.list_workspaces():
                items.append(DesktopTargetItem(ws.workspace_id, "workspace", ws))
        for v in self._vault_records:
            items.append(DesktopTargetItem(v.workspace_id, "obsidian", v))
        return items

    def inspect_target(self, target_id: str, kind: str) -> list[str]:
        if kind == "obsidian" and self._vaults is not None:
            inv = self._vaults.inspect_vault(target_id, max_notes=200)
            return [
                f"{n.relative_path}  |  {n.title}  |  tags: {', '.join(n.tags) or '-'}"
                for n in inv.notes
            ]
        if self._ws is not None:
            files = self._ws.inspect_files(target_id, max_files=200)
            return [f"{f.relative_path}  ({f.size_bytes} bytes)" for f in files]
        return []

    def run_local_task(
        self,
        *,
        target_id: str,
        kind: str,
        prompt: str,
        model: str | None = None,
        category_hint: TaskCategory = TaskCategory.LOCAL_READ_ONLY,
        cancel_event: Event | None = None,
    ) -> TaskRecord:
        target_record: WorkspaceRecord | None = None
        context_text: str | None = None
        if kind == "obsidian" and self._vaults is not None:
            target_record = self._vaults.get_vault(target_id)
            hits = self._vaults.search_vault(target_id, prompt, max_results=3)
            if hits:
                context_text = "Matching Obsidian notes: " + ", ".join(
                    f"{h.title} ({h.relative_path})" for h in hits
                )
        elif self._ws is not None:
            target_record = self._ws.get(target_id)

        health = self.probe_health()
        resources = self._resource_collector()
        selected_model = model or self._config.default_model or "qwen3:8b"
        task = self._tasks.execute_task(
            workspace=target_record,
            prompt=prompt,
            provider_health=health,
            selected_model=selected_model,
            resources=resources,
            category_hint=category_hint,
            context_text=context_text,
            cancel_event=cancel_event,
        )
        if (
            task.decision.category == TaskCategory.LOCAL_PROPOSE_CHANGE
            and task.result_text
            and target_record is not None
            and kind != "obsidian"
        ):
            changes = parse_proposed_file_blocks(task.result_text)
            if changes:
                try:
                    self._approvals.propose(
                        task_id=task.task_id,
                        workspace=target_record,
                        changes=changes,
                        operator_session_id="desktop-ui",
                    )
                except LABError:
                    pass
        return task

    def recent_tasks(self, limit: int = 30) -> list[TaskRecord]:
        if self._repo is None:
            return []
        return self._repo.list_recent(limit=limit)

    def search_tasks(self, query: str, limit: int = 30) -> list[TaskRecord]:
        if self._repo is None:
            return []
        if not query.strip():
            return self._repo.list_recent(limit=limit)
        return self._repo.search_fts(query, limit=limit)

    def list_proposals(self, limit: int = 50) -> list[ApprovalRecord]:
        return self._approvals.list_proposals(limit=limit)

    def status_view(
        self,
        *,
        provider_status: ProviderStatus | None = None,
        resources: ResourceSnapshot | None = None,
    ) -> DesktopStatusView:
        health = self.probe_health()
        snap = resources or self._resource_collector()
        recent = self.recent_tasks(limit=20)
        ws_count = len(self._ws.list_workspaces()) if self._ws is not None else 0
        return DesktopStatusView(
            provider_status=(
                provider_status.value if provider_status is not None else health.status.value
            ),
            provider_name=health.provider.value,
            provider_endpoint=health.endpoint,
            provider_version=health.version,
            ram_free_mb=snap.ram_free_mb,
            vram_free_mb=snap.vram_free_mb,
            recent_task_count=len(recent),
            workspace_count=ws_count,
            vault_count=len(self._vault_records),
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

    def apply_proposal(self, task_id: str) -> tuple[ApprovalRecord, list[Path]]:
        rec = self._approvals.get(task_id)
        if self._ws is None:
            raise ValueError("WorkspaceService not attached to DesktopPresenter.")
        ws = self._ws.get(rec.workspace_id)
        return self._approvals.apply_approved(task_id, workspace=ws)
