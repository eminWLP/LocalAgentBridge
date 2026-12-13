"""Task orchestration service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from localagentbridge.application.routing import RoutingRequest, route_task
from localagentbridge.domain.entities import (
    ProviderHealth,
    ResourceSnapshot,
    TaskRecord,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import RiskLevel, TaskCategory, TaskStatus
from localagentbridge.ports.task_repository import TaskRepository


class InMemoryTaskRepository:
    """Default in-memory TaskRepository before SQLite arrives in Sprint 6."""

    def __init__(self) -> None:
        self._tasks: dict[str, TaskRecord] = {}

    def save(self, task: TaskRecord) -> None:
        self._tasks[task.task_id] = task

    def get(self, task_id: str) -> TaskRecord | None:
        return self._tasks.get(task_id)

    def list_recent(self, limit: int = 20) -> list[TaskRecord]:
        return list(reversed(list(self._tasks.values())))[:limit]


class TaskService:
    """Creates and persists routed task records."""

    def __init__(self, repository: TaskRepository | None = None) -> None:
        self._repo: TaskRepository = repository or InMemoryTaskRepository()

    def submit(
        self,
        *,
        workspace: WorkspaceRecord | None,
        prompt: str,
        provider_health: ProviderHealth | None,
        selected_model: str | None,
        resources: ResourceSnapshot,
        category_hint: TaskCategory = TaskCategory.LOCAL_READ_ONLY,
        risk_class: RiskLevel = RiskLevel.LOW,
    ) -> TaskRecord:
        decision = route_task(
            RoutingRequest(
                prompt=prompt,
                workspace=workspace,
                provider_health=provider_health,
                selected_model=selected_model,
                resources=resources,
                category_hint=category_hint,
                risk_class=risk_class,
            )
        )
        status = (
            TaskStatus.REJECTED if decision.category == TaskCategory.REJECTED else TaskStatus.ROUTED
        )
        task = TaskRecord(
            task_id=uuid.uuid4().hex[:12],
            workspace_id=workspace.workspace_id if workspace else "",
            prompt=prompt,
            status=status,
            decision=decision,
            created_at=datetime.now(UTC).isoformat(),
        )
        self._repo.save(task)
        return task

    def get(self, task_id: str) -> TaskRecord | None:
        return self._repo.get(task_id)
