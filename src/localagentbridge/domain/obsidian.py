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


@dataclass(frozen=True, slots=True)
class VaultInventory:
    """Metadata-only summary of a registered Obsidian Vault."""

    vault_id: str
    note_count: int
    unique_tags: tuple[str, ...]
    notes: tuple[VaultNoteMetadata, ...]
