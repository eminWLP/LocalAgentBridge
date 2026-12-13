"""Safe, read-only Obsidian Markdown vault reader (ADR-011 & ADR-007)."""

from __future__ import annotations

import re
from pathlib import Path

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.obsidian import VaultNoteMetadata
from localagentbridge.infrastructure.filesystem.safe_paths import read_safe_text_file
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
_TAG_RE = re.compile(r"(?<!\w)#([A-Za-z0-9_/-]+)")


def parse_safe_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse simple YAML frontmatter without executing YAML constructors."""
    cleaned = text.lstrip("\ufeff")
    lines = cleaned.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, cleaned

    meta: dict[str, str] = {}
    end_idx = -1
    for idx, line in enumerate(lines[1:], start=1):
        stripped = line.strip()
        if stripped == "---":
            end_idx = idx
            break
        if "!!" in stripped:
            continue
        if ":" in stripped:
            key, val = stripped.split(":", 1)
            k = key.strip()
            v = val.strip().strip("\"'")
            if k:
                meta[k] = v

    if end_idx == -1:
        return {}, text
    body = "\n".join(lines[end_idx + 1 :])
    return meta, body


def extract_note_metadata(
    relative_path: str,
    text: str,
    *,
    size_bytes: int,
) -> VaultNoteMetadata:
    """Extract title, frontmatter, #tags, and [[wikilinks]] from Markdown."""
    frontmatter, body = parse_safe_frontmatter(text)
    title = frontmatter.get("title") or Path(relative_path).stem

    wikilinks = tuple(dict.fromkeys(m.group(1).strip() for m in _WIKILINK_RE.finditer(body)))

    raw_tags: list[str] = []
    if "tags" in frontmatter:
        raw_tags.extend(
            t.strip().lstrip("#") for t in frontmatter["tags"].strip("[]").split(",") if t.strip()
        )
    raw_tags.extend(m.group(1) for m in _TAG_RE.finditer(body))
    tags = tuple(dict.fromkeys(t for t in raw_tags if t))

    return VaultNoteMetadata(
        relative_path=relative_path,
        title=title,
        tags=tags,
        wikilinks=wikilinks,
        frontmatter=frontmatter,
        size_bytes=size_bytes,
    )


class LocalObsidianVaultReader:
    """Implements ObsidianVaultPort using ADR-007 safe_paths and .obsidian/** exclusions."""

    def __init__(self, workspace_reader: LocalWorkspaceReader | None = None) -> None:
        self._ws_reader = workspace_reader or LocalWorkspaceReader()

    def list_notes(
        self,
        vault: WorkspaceRecord,
        *,
        max_notes: int = 500,
        max_total_bytes: int = 2 * 1024 * 1024,
    ) -> list[VaultNoteMetadata]:
        entries = self._ws_reader.list_files(
            vault,
            max_files=max_notes,
            max_total_bytes=max_total_bytes,
        )
        notes: list[VaultNoteMetadata] = []
        for entry in entries:
            if not entry.relative_path.lower().endswith(".md"):
                continue
            text = self.read_note_bounded(vault, entry.relative_path)
            notes.append(
                extract_note_metadata(
                    entry.relative_path,
                    text,
                    size_bytes=entry.size_bytes,
                )
            )
        return notes

    def read_note_bounded(
        self,
        vault: WorkspaceRecord,
        relative_path: str,
        *,
        max_bytes: int = 65536,
    ) -> str:
        return read_safe_text_file(
            Path(vault.root_path),
            relative_path,
            max_bytes=max_bytes,
            allow_hardlinks=vault.allow_hardlinks,
        )

    def search_notes(
        self,
        vault: WorkspaceRecord,
        query: str,
        *,
        max_results: int = 20,
    ) -> list[VaultNoteMetadata]:
        needle = query.strip().lower()
        if not needle:
            return []
        matches: list[VaultNoteMetadata] = []
        for note in self.list_notes(vault):
            haystack = " ".join(
                [note.title, note.relative_path, *note.tags, *note.wikilinks]
            ).lower()
            if needle in haystack:
                matches.append(note)
            else:
                body = self.read_note_bounded(vault, note.relative_path).lower()
                if needle in body:
                    matches.append(note)
            if len(matches) >= max_results:
                break
        return matches
