"""Task repository port."""

from __future__ import annotations

from typing import Protocol

from localagentbridge.domain.entities import TaskRecord


class TaskRepository(Protocol):
    """Persistence contract for task records."""

    def save(self, task: TaskRecord) -> None:
        """Persist or update a task record."""
        ...

    def get(self, task_id: str) -> TaskRecord | None:
        """Fetch a task by ID."""
        ...

    def list_recent(self, limit: int = 20) -> list[TaskRecord]:
        """Return recent tasks ordered newest-first."""
        ...

    def search_fts(self, query: str, *, limit: int = 20) -> list[TaskRecord]:
        """Search tasks by prompt text."""
        ...
