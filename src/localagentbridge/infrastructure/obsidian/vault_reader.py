"""Safe, read-only Obsidian Markdown vault reader (ADR-011 & ADR-007)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.obsidian import VaultNoteMetadata
from localagentbridge.infrastructure.filesystem.safe_paths import read_safe_text_file
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader

_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
_TAG_RE = re.compile(
    r"(?:^|[\s,(])#([A-Za-z0-9_\u00C0-\u024F/-]*[A-Za-z_\u00C0-\u024F][A-Za-z0-9_\u00C0-\u024F/-]*)"
)
_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_\u00C0-\u024F-]+")


def parse_safe_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse simple YAML frontmatter (including multi-line lists) without YAML constructors."""
    cleaned = text.lstrip("\ufeff")
    lines = cleaned.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, cleaned

    meta: dict[str, str] = {}
    list_buffers: dict[str, list[str]] = {}
    current_list_key: str | None = None
    end_idx = -1

    for idx, line in enumerate(lines[1:], start=1):
        stripped = line.strip()
        if stripped == "---":
            end_idx = idx
            break
        if not stripped or stripped.startswith("#"):
            continue
        if "!!" in stripped:
            continue
        if stripped.startswith("- ") and current_list_key is not None:
            item = stripped[2:].strip().strip("\"'")
            if item and "!!" not in item:
                list_buffers[current_list_key].append(item)
            continue
        if ":" in stripped:
            key, val = stripped.split(":", 1)
            k = key.strip()
            v = val.strip().strip("\"'")
            if not k:
                current_list_key = None
                continue
            if v == "":
                current_list_key = k
                list_buffers.setdefault(k, [])
            else:
                current_list_key = None
                meta[k] = v
        else:
            current_list_key = None

    if end_idx == -1:
        return {}, text

    for k, items in list_buffers.items():
        if items:
            meta[k] = ", ".join(items)
    body = "\n".join(lines[end_idx + 1 :])
    return meta, body


def _parse_csv_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [
        item.strip().strip("\"'").lstrip("#") for item in raw.strip("[]").split(",") if item.strip()
    ]


def extract_headings(body: str) -> tuple[str, ...]:
    """Extract Markdown headings outside fenced code blocks."""
    headings: list[str] = []
    in_fence = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(line)
        if m:
            heading = m.group(2).strip().rstrip("#").strip()
            if heading:
                headings.append(heading)
    return tuple(dict.fromkeys(headings))


def extract_note_metadata(
    relative_path: str,
    text: str,
    *,
    size_bytes: int,
) -> VaultNoteMetadata:
    """Extract title, aliases, frontmatter, #tags, headings, and [[wikilinks]] from Markdown."""
    frontmatter, body = parse_safe_frontmatter(text)
    title = frontmatter.get("title") or Path(relative_path).stem

    wikilinks = tuple(dict.fromkeys(m.group(1).strip() for m in _WIKILINK_RE.finditer(body)))

    raw_tags: list[str] = []
    raw_tags.extend(_parse_csv_list(frontmatter.get("tags")))
    raw_tags.extend(m.group(1) for m in _TAG_RE.finditer(body))
    tags = tuple(dict.fromkeys(t for t in raw_tags if t))

    aliases = tuple(
        dict.fromkeys(
            _parse_csv_list(frontmatter.get("aliases")) + _parse_csv_list(frontmatter.get("alias"))
        )
    )
    headings = extract_headings(body)
    digest = hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()

    return VaultNoteMetadata(
        relative_path=relative_path,
        title=title,
        tags=tags,
        wikilinks=wikilinks,
        frontmatter=frontmatter,
        size_bytes=size_bytes,
        aliases=aliases,
        headings=headings,
        content_sha256=digest,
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
        tokens = [tok.lower() for tok in _TOKEN_RE.findall(needle) if len(tok) >= 2]
        if not tokens:
            tokens = [needle]

        scored: list[tuple[float, VaultNoteMetadata]] = []
        for note in self.list_notes(vault):
            title_l = note.title.lower()
            aliases_l = " ".join(note.aliases).lower()
            tags_l = " ".join(note.tags).lower()
            links_l = " ".join(note.wikilinks).lower()
            headings_l = " ".join(note.headings).lower()
            path_l = note.relative_path.lower()

            score = 0.0
            if needle in title_l:
                score += 12.0
            if needle in path_l or needle in tags_l or needle in aliases_l:
                score += 8.0
            for tok in tokens:
                if tok in title_l:
                    score += 5.0
                if tok in aliases_l:
                    score += 4.0
                if tok in tags_l or tok in links_l:
                    score += 3.0
                if tok in headings_l:
                    score += 2.5
                if tok in path_l:
                    score += 1.5

            body = self.read_note_bounded(vault, note.relative_path).lower()
            if needle in body:
                score += 6.0
            for tok in tokens:
                if tok in body:
                    score += 1.0

            if score > 0:
                scored.append((score, note))

        scored.sort(key=lambda item: (-item[0], item[1].relative_path))
        return [note for _, note in scored[:max_results]]
