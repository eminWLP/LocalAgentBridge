"""Bounded, read-only WorkspacePort implementation."""

from __future__ import annotations

import os
from pathlib import Path

from localagentbridge.domain.entities import FileEntry, WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import PathSafetyError
from localagentbridge.infrastructure.filesystem.file_identity import (
    get_canonical_long_path,
    get_file_identity,
    is_reparse_point,
)
from localagentbridge.infrastructure.filesystem.ignore_rules import is_excluded_relative_path
from localagentbridge.infrastructure.filesystem.safe_paths import read_safe_text_file


class LocalWorkspaceReader:
    """Implements WorkspacePort using ADR-007 safe_paths."""

    def list_files(
        self,
        workspace: WorkspaceRecord,
        *,
        max_files: int = 500,
        max_depth: int = 10,
        max_total_bytes: int = 2 * 1024 * 1024,
    ) -> list[FileEntry]:
        root = get_canonical_long_path(Path(workspace.root_path))
        if not root.exists() or not root.is_dir():
            raise PathSafetyError(ErrorCode.NOT_FOUND, f"Workspace root not found: {root}")
        if is_reparse_point(root):
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Workspace root is a reparse point/symlink: {root}",
            )

        entries: list[FileEntry] = []
        self._walk_dir(
            root=root,
            current=root,
            depth=0,
            max_depth=max_depth,
            max_files=max_files,
            max_total_bytes=max_total_bytes,
            total_bytes_acc=[0],
            allow_hardlinks=workspace.allow_hardlinks,
            entries=entries,
        )
        return entries

    def _walk_dir(
        self,
        *,
        root: Path,
        current: Path,
        depth: int,
        max_depth: int,
        max_files: int,
        max_total_bytes: int,
        total_bytes_acc: list[int],
        allow_hardlinks: bool,
        entries: list[FileEntry],
    ) -> None:
        if depth > max_depth or len(entries) >= max_files:
            return

        with os.scandir(current) as it:
            items = sorted(it, key=lambda d: d.name.lower())

        for item in items:
            if len(entries) >= max_files:
                return
            item_path = Path(item.path)
            if is_reparse_point(item_path) or item.is_symlink():
                continue

            long_item_path = get_canonical_long_path(item_path)
            rel_str = long_item_path.relative_to(root).as_posix()
            if is_excluded_relative_path(rel_str):
                continue

            if item.is_dir(follow_symlinks=False):
                self._walk_dir(
                    root=root,
                    current=item_path,
                    depth=depth + 1,
                    max_depth=max_depth,
                    max_files=max_files,
                    max_total_bytes=max_total_bytes,
                    total_bytes_acc=total_bytes_acc,
                    allow_hardlinks=allow_hardlinks,
                    entries=entries,
                )
            elif item.is_file(follow_symlinks=False):
                identity = get_file_identity(item_path)
                if not allow_hardlinks and identity.link_count > 1:
                    continue
                size_bytes = item.stat(follow_symlinks=False).st_size
                if total_bytes_acc[0] + size_bytes > max_total_bytes:
                    continue
                total_bytes_acc[0] += size_bytes
                entries.append(
                    FileEntry(
                        relative_path=rel_str,
                        size_bytes=size_bytes,
                    )
                )

    def read_text_bounded(
        self,
        workspace: WorkspaceRecord,
        relative_path: str,
        *,
        max_bytes: int = 65536,
    ) -> str:
        return read_safe_text_file(
            Path(workspace.root_path),
            relative_path,
            max_bytes=max_bytes,
            allow_hardlinks=workspace.allow_hardlinks,
        )
