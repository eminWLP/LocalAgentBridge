"""Domain entities for read-only Obsidian Vaults (ADR-011)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class VaultNoteMetadata:
    """Metadata extracted from a Markdown note without exposing body text."""

    relative_path: str
    title: str
    tags: tuple[str, ...] = ()
    wikilinks: tuple[str, ...] = ()
    frontmatter: dict[str, str] = field(default_factory=dict)
    size_bytes: int = 0
    aliases: tuple[str, ...] = ()
    headings: tuple[str, ...] = ()
    content_sha256: str = ""


@dataclass(frozen=True, slots=True)
class VaultInventory:
    """Metadata-only summary of a registered Obsidian Vault."""

    vault_id: str
    note_count: int
    unique_tags: tuple[str, ...]
    notes: tuple[VaultNoteMetadata, ...]


@dataclass(frozen=True, slots=True)
class VaultSearchHit:
    """Ranked Second Brain search result with optional snippet and backlinks."""

    note: VaultNoteMetadata
    score: float
    snippet: str = ""
    matched_heading: str | None = None
    backlinks: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class VaultGraphSummary:
    """Bidirectional [[wikilink]] Knowledge Graph summary for a vault."""

    vault_id: str
    note_count: int
    edge_count: int
    backlinks: dict[str, tuple[str, ...]]
    hub_notes: tuple[tuple[str, int], ...]
    orphan_notes: tuple[str, ...]
    tag_counts: dict[str, int]
