"""SQLite FTS5 BM25 + section-chunk index for Obsidian Vaults (ADR-011)."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path

from localagentbridge.domain.obsidian import VaultNoteMetadata, VaultSearchHit

_TOKEN_RE = re.compile(r"[A-Za-z0-9_\u00C0-\u024F-]+")
_HEADING_LINE_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")

_VAULT_INDEX_SQL = """
CREATE TABLE IF NOT EXISTS obsidian_notes (
    vault_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    title TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    tags_text TEXT NOT NULL DEFAULT '',
    wikilinks_json TEXT NOT NULL,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    headings_json TEXT NOT NULL DEFAULT '[]',
    content_sha256 TEXT NOT NULL DEFAULT '',
    size_bytes INTEGER NOT NULL,
    body_preview TEXT NOT NULL,
    PRIMARY KEY (vault_id, relative_path)
);

CREATE VIRTUAL TABLE IF NOT EXISTS obsidian_notes_fts USING fts5(
    vault_id UNINDEXED,
    relative_path UNINDEXED,
    title,
    tags_text,
    body_preview,
    content='obsidian_notes',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS obsidian_notes_ai AFTER INSERT ON obsidian_notes BEGIN
    INSERT INTO obsidian_notes_fts(rowid, vault_id, relative_path, title, tags_text, body_preview)
    VALUES (new.rowid, new.vault_id, new.relative_path, new.title, new.tags_text, new.body_preview);
END;

CREATE TRIGGER IF NOT EXISTS obsidian_notes_ad AFTER DELETE ON obsidian_notes BEGIN
    INSERT INTO obsidian_notes_fts(
        obsidian_notes_fts, rowid, vault_id, relative_path, title, tags_text, body_preview
    )
    VALUES (
        'delete', old.rowid, old.vault_id, old.relative_path,
        old.title, old.tags_text, old.body_preview
    );
END;

CREATE TABLE IF NOT EXISTS obsidian_chunks (
    vault_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    heading TEXT NOT NULL,
    chunk_text TEXT NOT NULL,
    PRIMARY KEY (vault_id, relative_path, chunk_index)
);

CREATE VIRTUAL TABLE IF NOT EXISTS obsidian_chunks_fts USING fts5(
    vault_id UNINDEXED,
    relative_path UNINDEXED,
    heading,
    chunk_text,
    content='obsidian_chunks',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS obsidian_chunks_ai AFTER INSERT ON obsidian_chunks BEGIN
    INSERT INTO obsidian_chunks_fts(rowid, vault_id, relative_path, heading, chunk_text)
    VALUES (new.rowid, new.vault_id, new.relative_path, new.heading, new.chunk_text);
END;

CREATE TRIGGER IF NOT EXISTS obsidian_chunks_ad AFTER DELETE ON obsidian_chunks BEGIN
    INSERT INTO obsidian_chunks_fts(
        obsidian_chunks_fts, rowid, vault_id, relative_path, heading, chunk_text
    )
    VALUES ('delete', old.rowid, old.vault_id, old.relative_path, old.heading, old.chunk_text);
END;
"""


def chunk_markdown_sections(
    text: str,
    *,
    default_heading: str = "",
    max_chunk_chars: int = 800,
) -> list[tuple[str, str]]:
    """Split Markdown text into bounded (heading, chunk_text) sections."""
    sections: list[tuple[str, list[str]]] = []
    current_heading = default_heading
    current_lines: list[str] = []

    for line in text.splitlines():
        m = _HEADING_LINE_RE.match(line)
        if m:
            if current_lines:
                sections.append((current_heading, current_lines))
            current_heading = m.group(2).strip().rstrip("#").strip()
            current_lines = [line]
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, current_lines))

    chunks: list[tuple[str, str]] = []
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        if len(body) <= max_chunk_chars:
            chunks.append((heading, body))
        else:
            for start in range(0, len(body), max_chunk_chars):
                part = body[start : start + max_chunk_chars].strip()
                if part:
                    chunks.append((heading, part))
    return chunks or [(default_heading, text[:max_chunk_chars])]


class ObsidianVaultIndex:
    """Bounded SQLite FTS5 BM25 + section-chunk index for Obsidian notes."""

    def __init__(self, db_path: Path | str) -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(_VAULT_INDEX_SQL)
            self._ensure_schema_columns()

    def _ensure_schema_columns(self) -> None:
        cols = {
            str(r["name"])
            for r in self._conn.execute("PRAGMA table_info(obsidian_notes)").fetchall()
        }
        migrations = {
            "tags_text": "ALTER TABLE obsidian_notes ADD COLUMN tags_text TEXT NOT NULL DEFAULT ''",
            "aliases_json": (
                "ALTER TABLE obsidian_notes ADD COLUMN aliases_json TEXT NOT NULL DEFAULT '[]'"
            ),
            "headings_json": (
                "ALTER TABLE obsidian_notes ADD COLUMN headings_json TEXT NOT NULL DEFAULT '[]'"
            ),
            "content_sha256": (
                "ALTER TABLE obsidian_notes ADD COLUMN content_sha256 TEXT NOT NULL DEFAULT ''"
            ),
        }
        for col, sql in migrations.items():
            if col not in cols:
                self._conn.execute(sql)

    def has_indexed_vault(self, vault_id: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM obsidian_notes WHERE vault_id = ? LIMIT 1",
                (vault_id,),
            ).fetchone()
            return row is not None

    def index_notes(
        self,
        vault_id: str,
        notes: list[tuple[VaultNoteMetadata, str]],
        *,
        preview_chars: int = 2000,
    ) -> int:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM obsidian_chunks WHERE vault_id = ?", (vault_id,))
            self._conn.execute("DELETE FROM obsidian_notes WHERE vault_id = ?", (vault_id,))
            for meta, body in notes:
                self._insert_note_and_chunks(vault_id, meta, body, preview_chars=preview_chars)
        return len(notes)

    def index_notes_incremental(
        self,
        vault_id: str,
        notes: list[tuple[VaultNoteMetadata, str]],
        *,
        preview_chars: int = 2000,
    ) -> tuple[int, int]:
        """Incrementally index notes by content_sha256; return (indexed_count, skipped_count)."""
        with self._lock, self._conn:
            existing_rows = self._conn.execute(
                "SELECT relative_path, content_sha256 FROM obsidian_notes WHERE vault_id = ?",
                (vault_id,),
            ).fetchall()
            existing = {str(r["relative_path"]): str(r["content_sha256"]) for r in existing_rows}
            incoming_paths = {meta.relative_path for meta, _ in notes}

            for stale_path in set(existing) - incoming_paths:
                self._conn.execute(
                    "DELETE FROM obsidian_chunks WHERE vault_id = ? AND relative_path = ?",
                    (vault_id, stale_path),
                )
                self._conn.execute(
                    "DELETE FROM obsidian_notes WHERE vault_id = ? AND relative_path = ?",
                    (vault_id, stale_path),
                )

            indexed = 0
            skipped = 0
            for meta, body in notes:
                if meta.content_sha256 and existing.get(meta.relative_path) == meta.content_sha256:
                    skipped += 1
                    continue
                self._conn.execute(
                    "DELETE FROM obsidian_chunks WHERE vault_id = ? AND relative_path = ?",
                    (vault_id, meta.relative_path),
                )
                self._conn.execute(
                    "DELETE FROM obsidian_notes WHERE vault_id = ? AND relative_path = ?",
                    (vault_id, meta.relative_path),
                )
                self._insert_note_and_chunks(vault_id, meta, body, preview_chars=preview_chars)
                indexed += 1
            return indexed, skipped

    def _insert_note_and_chunks(
        self,
        vault_id: str,
        meta: VaultNoteMetadata,
        body: str,
        *,
        preview_chars: int = 2000,
    ) -> None:
        tags_text = " ".join([*meta.tags, *meta.aliases, *meta.headings])
        self._conn.execute(
            """
            INSERT INTO obsidian_notes(
                vault_id, relative_path, title, tags_json, tags_text,
                wikilinks_json, aliases_json, headings_json,
                content_sha256, size_bytes, body_preview
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vault_id,
                meta.relative_path,
                meta.title,
                json.dumps(list(meta.tags)),
                tags_text,
                json.dumps(list(meta.wikilinks)),
                json.dumps(list(meta.aliases)),
                json.dumps(list(meta.headings)),
                meta.content_sha256,
                meta.size_bytes,
                body[:preview_chars],
            ),
        )
        for idx, (heading, chunk_text) in enumerate(
            chunk_markdown_sections(body, default_heading=meta.title)
        ):
            self._conn.execute(
                """
                INSERT INTO obsidian_chunks(
                    vault_id, relative_path, chunk_index, heading, chunk_text
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (vault_id, meta.relative_path, idx, heading, chunk_text),
            )

    def _row_to_metadata(self, row: sqlite3.Row) -> VaultNoteMetadata:
        return VaultNoteMetadata(
            relative_path=str(row["relative_path"]),
            title=str(row["title"]),
            tags=tuple(json.loads(str(row["tags_json"]))),
            wikilinks=tuple(json.loads(str(row["wikilinks_json"]))),
            size_bytes=int(row["size_bytes"]),
            aliases=tuple(json.loads(str(row["aliases_json"]))),
            headings=tuple(json.loads(str(row["headings_json"]))),
            content_sha256=str(row["content_sha256"]),
        )

    def _run_fts_query(
        self,
        vault_id: str,
        fts_expr: str,
        *,
        tag: str | None,
        limit: int,
    ) -> list[VaultSearchHit]:
        note_rows = self._conn.execute(
            """
            SELECT n.*,
                   -bm25(obsidian_notes_fts, 10.0, 4.0, 2.0) AS score,
                   snippet(obsidian_notes_fts, 4, '[', ']', '...', 18) AS snip
            FROM obsidian_notes n
            JOIN obsidian_notes_fts f ON n.rowid = f.rowid
            WHERE n.vault_id = ? AND obsidian_notes_fts MATCH ?
            ORDER BY score DESC
            LIMIT ?
            """,
            (vault_id, fts_expr, limit * 2),
        ).fetchall()

        chunk_rows = self._conn.execute(
            """
            SELECT c.relative_path, c.heading,
                   -bm25(obsidian_chunks_fts, 4.0, 2.0) AS score,
                   snippet(obsidian_chunks_fts, 3, '[', ']', '...', 20) AS snip
            FROM obsidian_chunks c
            JOIN obsidian_chunks_fts f ON c.rowid = f.rowid
            WHERE c.vault_id = ? AND obsidian_chunks_fts MATCH ?
            ORDER BY score DESC
            LIMIT ?
            """,
            (vault_id, fts_expr, limit * 2),
        ).fetchall()

        chunk_best: dict[str, tuple[float, str, str]] = {}
        for cr in chunk_rows:
            rel = str(cr["relative_path"])
            c_score = float(cr["score"])
            if rel not in chunk_best or c_score > chunk_best[rel][0]:
                chunk_best[rel] = (c_score, str(cr["heading"]), str(cr["snip"]))

        hits_by_path: dict[str, VaultSearchHit] = {}
        for row in note_rows:
            meta = self._row_to_metadata(row)
            if tag and tag.lower() not in {t.lower() for t in meta.tags}:
                continue
            c_info = chunk_best.get(meta.relative_path)
            score = max(float(row["score"]), c_info[0] if c_info else 0.0)
            snippet = (c_info[2] if c_info else str(row["snip"])).strip()
            heading = c_info[1] if c_info and c_info[1] else None
            hits_by_path[meta.relative_path] = VaultSearchHit(
                note=meta,
                score=round(score, 4),
                snippet=snippet,
                matched_heading=heading,
            )

        for rel, (c_score, heading, snip) in chunk_best.items():
            if rel in hits_by_path:
                continue
            note_row = self._conn.execute(
                "SELECT * FROM obsidian_notes WHERE vault_id = ? AND relative_path = ?",
                (vault_id, rel),
            ).fetchone()
            if note_row is None:
                continue
            meta = self._row_to_metadata(note_row)
            if tag and tag.lower() not in {t.lower() for t in meta.tags}:
                continue
            hits_by_path[rel] = VaultSearchHit(
                note=meta,
                score=round(c_score, 4),
                snippet=snip.strip(),
                matched_heading=heading or None,
            )

        ranked = sorted(hits_by_path.values(), key=lambda h: (-h.score, h.note.relative_path))
        return ranked[:limit]

    def search_hits(
        self,
        vault_id: str,
        query: str,
        *,
        tag: str | None = None,
        limit: int = 10,
    ) -> list[VaultSearchHit]:
        tokens = [tok.replace('"', '""') for tok in _TOKEN_RE.findall(query) if len(tok) >= 2]
        if not tokens:
            tokens = [tok.replace('"', '""') for tok in query.split() if tok.strip()]
        if not tokens:
            return []

        with self._lock:
            and_expr = " ".join(f'"{tok}"' for tok in tokens)
            hits = self._run_fts_query(vault_id, and_expr, tag=tag, limit=limit)
            if not hits and len(tokens) > 1:
                or_expr = " OR ".join(f'"{tok}"' for tok in tokens)
                hits = self._run_fts_query(vault_id, or_expr, tag=tag, limit=limit)
            return hits

    def search(
        self,
        vault_id: str,
        query: str,
        *,
        limit: int = 20,
    ) -> list[VaultNoteMetadata]:
        return [hit.note for hit in self.search_hits(vault_id, query, limit=limit)]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
