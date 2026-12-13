"""Port for read-only Obsidian Vault access (ADR-011)."""

from __future__ import annotations

from typing import Protocol

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.obsidian import VaultNoteMetadata


class ObsidianVaultPort(Protocol):
    """Contract for reading and searching local Obsidian Markdown vaults."""

    def list_notes(
        self,
        vault: WorkspaceRecord,
        *,
        max_notes: int = 500,
    ) -> list[VaultNoteMetadata]:
        """List non-excluded Markdown notes and their metadata."""
        ...

    def read_note_bounded(
        self,
        vault: WorkspaceRecord,
        relative_path: str,
        *,
        max_bytes: int = 65536,
    ) -> str:
        """Safely read bounded UTF-8 text of a single Markdown note."""
        ...

    def search_notes(
        self,
        vault: WorkspaceRecord,
        query: str,
        *,
        max_results: int = 20,
    ) -> list[VaultNoteMetadata]:
        """Search notes locally by title, tag, wikilink, or bounded content."""
        ...
