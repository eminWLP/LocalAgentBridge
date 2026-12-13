"""Port for read-only Obsidian Vault access and indexing (ADR-011)."""

from __future__ import annotations

from typing import Protocol

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.obsidian import VaultNoteMetadata, VaultSearchHit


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


class VaultIndexPort(Protocol):
    """Contract for persistent FTS5 indexing and ranked Second Brain search."""

    def index_notes_incremental(
        self,
        vault_id: str,
        notes: list[tuple[VaultNoteMetadata, str]],
    ) -> tuple[int, int]:
        """Index notes incrementally; return (indexed_count, skipped_count)."""
        ...

    def search_hits(
        self,
        vault_id: str,
        query: str,
        *,
        tag: str | None = None,
        limit: int = 10,
    ) -> list[VaultSearchHit]:
        """Search indexed notes and chunks with BM25 ranking."""
        ...

    def has_indexed_vault(self, vault_id: str) -> bool:
        """Return True if at least one note is indexed for vault_id."""
        ...
