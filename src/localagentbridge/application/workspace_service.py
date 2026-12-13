"""Workspace registration and read-only inspection service."""

from __future__ import annotations

from localagentbridge.domain.entities import FileEntry, WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError
from localagentbridge.ports.workspace import WorkspacePort


class WorkspaceService:
    """Manages CLI-registered workspaces and bounded read-only access."""

    def __init__(self, reader: WorkspacePort) -> None:
        self._reader = reader
        self._workspaces: dict[str, WorkspaceRecord] = {}

    def register(
        self,
        workspace_id: str,
        root_path: str,
        *,
        read_only: bool = True,
        egress_mode: str = "metadata",
        allow_hardlinks: bool = False,
    ) -> WorkspaceRecord:
        record = WorkspaceRecord(
            workspace_id=workspace_id,
            root_path=root_path,
            read_only=read_only,
            egress_mode=egress_mode,
            allow_hardlinks=allow_hardlinks,
        )
        self._workspaces[workspace_id] = record
        return record

    def get(self, workspace_id: str) -> WorkspaceRecord:
        record = self._workspaces.get(workspace_id)
        if record is None:
            raise LABError(ErrorCode.NOT_FOUND, f"Workspace {workspace_id!r} is not registered.")
        return record

    def list_workspaces(self) -> list[WorkspaceRecord]:
        return list(self._workspaces.values())

    def inspect_files(
        self,
        workspace_id: str,
        *,
        max_files: int = 500,
        max_depth: int = 10,
    ) -> list[FileEntry]:
        ws = self.get(workspace_id)
        return self._reader.list_files(ws, max_files=max_files, max_depth=max_depth)

    def read_text(self, workspace_id: str, relative_path: str, *, max_bytes: int = 65536) -> str:
        ws = self.get(workspace_id)
        return self._reader.read_text_bounded(ws, relative_path, max_bytes=max_bytes)
