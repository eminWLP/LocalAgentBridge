"""Workspace read-only port and target-path validation callback."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from localagentbridge.domain.entities import FileEntry, WorkspaceRecord

TargetPathValidator = Callable[[Path, str, bool], tuple[Path, str]]


class WorkspacePort(Protocol):
    """Port for bounded, read-only workspace inspection."""

    def list_files(
        self,
        workspace: WorkspaceRecord,
        *,
        max_files: int = 500,
        max_depth: int = 10,
        max_total_bytes: int = 2 * 1024 * 1024,
    ) -> list[FileEntry]:
        """List non-excluded files under workspace root."""
        ...

    def read_text_bounded(
        self,
        workspace: WorkspaceRecord,
        relative_path: str,
        *,
        max_bytes: int = 65536,
    ) -> str:
        """Safely read a bounded UTF-8 text file inside workspace."""
        ...
