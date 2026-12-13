"""SQLite FTS5 index for fast, bounded Obsidian Vault search (ADR-011)."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from localagentbridge.domain.obsidian import VaultNoteMetadata

_VAULT_INDEX_SQL = """
CREATE TABLE IF NOT EXISTS obsidian_notes (
    vault_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    title TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    wikilinks_json TEXT NOT NULL,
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
    VALUES (new.rowid, new.vault_id, new.relative_path, new.title, new.tags_json, new.body_preview);
END;

CREATE TRIGGER IF NOT EXISTS obsidian_notes_ad AFTER DELETE ON obsidian_notes BEGIN
    INSERT INTO obsidian_notes_fts(
        obsidian_notes_fts, rowid, vault_id, relative_path, title, tags_text, body_preview
    )
    VALUES (
        'delete', old.rowid, old.vault_id, old.relative_path,
        old.title, old.tags_json, old.body_preview
    );
END;
"""


class ObsidianVaultIndex:
    """Bounded SQLite FTS5 index for non-excluded Markdown notes."""

    def __init__(self, db_path: Path | str) -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(_VAULT_INDEX_SQL)

    def index_notes(
        self,
        vault_id: str,
        notes: list[tuple[VaultNoteMetadata, str]],
        *,
        preview_chars: int = 2000,
    ) -> int:
        with self._conn:
            self._conn.execute("DELETE FROM obsidian_notes WHERE vault_id = ?", (vault_id,))
            for meta, body in notes:
                self._conn.execute(
                    """
                    INSERT INTO obsidian_notes(
                        vault_id, relative_path, title, tags_json,
                        wikilinks_json, size_bytes, body_preview
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vault_id,
                        meta.relative_path,
                        meta.title,
                        json.dumps(list(meta.tags)),
                        json.dumps(list(meta.wikilinks)),
                        meta.size_bytes,
                        body[:preview_chars],
                    ),
                )
        return len(notes)

    def search(
        self,
        vault_id: str,
        query: str,
        *,
        limit: int = 20,
    ) -> list[VaultNoteMetadata]:
        tokens = [tok.replace('"', '""') for tok in query.split() if tok.strip()]
        if not tokens:
            return []
        formatted = " ".join(f'"{tok}"' for tok in tokens)
        rows = self._conn.execute(
            """
            SELECT n.*
            FROM obsidian_notes n
            JOIN obsidian_notes_fts f ON n.rowid = f.rowid
            WHERE n.vault_id = ? AND obsidian_notes_fts MATCH ?
            LIMIT ?
            """,
            (vault_id, formatted, limit),
        ).fetchall()
        return [
            VaultNoteMetadata(
                relative_path=str(r["relative_path"]),
                title=str(r["title"]),
                tags=tuple(json.loads(str(r["tags_json"]))),
                wikilinks=tuple(json.loads(str(r["wikilinks_json"]))),
                size_bytes=int(r["size_bytes"]),
            )
            for r in rows
        ]

    def close(self) -> None:
        self._conn.close()
