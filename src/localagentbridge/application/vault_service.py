"""Application service for read-only Obsidian Vaults & Knowledge Graph (ADR-011 & ADR-005)."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import PurePosixPath

from localagentbridge.application.egress_service import (
    EgressEnvelope,
    EgressService,
    redact_secrets,
)
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode, FileRiskClass
from localagentbridge.domain.errors import LABError
from localagentbridge.domain.obsidian import (
    VaultGraphSummary,
    VaultInventory,
    VaultNoteMetadata,
    VaultSearchHit,
)
from localagentbridge.ports.vault import ObsidianVaultPort, VaultIndexPort


class VaultService:
    """Coordinates CLI-registered Obsidian vaults, FTS5 search, Knowledge Graph, and Graph-RAG."""

    def __init__(
        self,
        reader: ObsidianVaultPort,
        egress_service: EgressService | None = None,
        index: VaultIndexPort | None = None,
    ) -> None:
        self._reader = reader
        self._egress = egress_service or EgressService()
        self._index = index
        self._vaults: dict[str, WorkspaceRecord] = {}

    def register_vault(
        self,
        vault_id: str,
        root_path: str,
        *,
        egress_mode: str = "metadata",
        allow_hardlinks: bool = False,
    ) -> WorkspaceRecord:
        record = WorkspaceRecord(
            workspace_id=vault_id,
            root_path=root_path,
            read_only=True,
            egress_mode=egress_mode,
            allow_hardlinks=allow_hardlinks,
        )
        self._vaults[vault_id] = record
        return record

    def get_vault(self, vault_id: str) -> WorkspaceRecord:
        record = self._vaults.get(vault_id)
        if record is None:
            raise LABError(ErrorCode.NOT_FOUND, f"Vault {vault_id!r} is not registered.")
        return record

    def inspect_vault(self, vault_id: str, *, max_notes: int = 500) -> VaultInventory:
        vault = self.get_vault(vault_id)
        notes = self._reader.list_notes(vault, max_notes=max_notes)
        all_tags = tuple(sorted({tag for n in notes for tag in n.tags}))
        return VaultInventory(
            vault_id=vault_id,
            note_count=len(notes),
            unique_tags=all_tags,
            notes=tuple(notes),
        )

    def sync_index(self, vault_id: str, *, max_notes: int = 500) -> tuple[int, int]:
        """Incrementally sync vault notes into the attached FTS5 index."""
        if self._index is None:
            return (0, 0)
        vault = self.get_vault(vault_id)
        notes = self._reader.list_notes(vault, max_notes=max_notes)
        pairs = [
            (note, self._reader.read_note_bounded(vault, note.relative_path)) for note in notes
        ]
        return self._index.index_notes_incremental(vault_id, pairs)

    def build_graph(self, vault_id: str, *, max_notes: int = 500) -> VaultGraphSummary:
        """Build bidirectional [[wikilink]] Knowledge Graph with backlinks, hubs, and orphans."""
        inv = self.inspect_vault(vault_id, max_notes=max_notes)
        lookup: dict[str, str] = {}
        for note in inv.notes:
            rel = note.relative_path
            stem = PurePosixPath(rel.replace("\\", "/")).stem
            for key in (rel, stem, note.title, *note.aliases):
                norm = key.strip().lower()
                if norm and norm not in lookup:
                    lookup[norm] = rel

        backlinks_map: dict[str, list[str]] = defaultdict(list)
        outlink_counts: dict[str, int] = {}
        tag_counts: Counter[str] = Counter()
        edge_count = 0

        for note in inv.notes:
            for tag in note.tags:
                tag_counts[tag] += 1
            seen_targets: set[str] = set()
            for link in note.wikilinks:
                target_rel = lookup.get(link.strip().lower())
                if (
                    target_rel
                    and target_rel != note.relative_path
                    and target_rel not in seen_targets
                ):
                    seen_targets.add(target_rel)
                    backlinks_map[target_rel].append(note.relative_path)
                    edge_count += 1
            outlink_counts[note.relative_path] = len(seen_targets)

        frozen_backlinks = {
            rel: tuple(sorted(sources)) for rel, sources in sorted(backlinks_map.items())
        }
        hub_notes = tuple(
            sorted(
                ((rel, len(sources)) for rel, sources in frozen_backlinks.items()),
                key=lambda item: (-item[1], item[0]),
            )[:10]
        )
        orphan_notes = tuple(
            sorted(
                n.relative_path
                for n in inv.notes
                if outlink_counts.get(n.relative_path, 0) == 0
                and n.relative_path not in frozen_backlinks
            )
        )
        return VaultGraphSummary(
            vault_id=vault_id,
            note_count=inv.note_count,
            edge_count=edge_count,
            backlinks=frozen_backlinks,
            hub_notes=hub_notes,
            orphan_notes=orphan_notes,
            tag_counts=dict(tag_counts.most_common()),
        )

    def inspect_vault_for_host(self, vault_id: str, *, max_notes: int = 500) -> EgressEnvelope:
        """Return metadata-only vault + graph summary for host agents (ADR-005)."""
        inv = self.inspect_vault(vault_id, max_notes=max_notes)
        graph = self.build_graph(vault_id, max_notes=max_notes)
        return self._egress.filter_metadata(
            {
                "vault_id": inv.vault_id,
                "note_count": inv.note_count,
                "edge_count": graph.edge_count,
                "unique_tags": list(inv.unique_tags),
                "tag_counts": graph.tag_counts,
                "notes": [
                    {
                        "relative_path": n.relative_path,
                        "title": n.title,
                        "tags": list(n.tags),
                        "wikilinks": list(n.wikilinks),
                        "backlink_count": len(graph.backlinks.get(n.relative_path, ())),
                        "size_bytes": n.size_bytes,
                    }
                    for n in inv.notes
                ],
            },
            provenance="lab.obsidian.metadata",
        )

    def search_vault(
        self, vault_id: str, query: str, *, max_results: int = 20
    ) -> list[VaultNoteMetadata]:
        vault = self.get_vault(vault_id)
        return self._reader.search_notes(vault, query, max_results=max_results)

    def search_vault_rich(
        self,
        vault_id: str,
        query: str,
        *,
        tag: str | None = None,
        max_results: int = 5,
    ) -> list[VaultSearchHit]:
        """Search vault via FTS5 BM25 or tokenized reader, enriched with backlinks."""
        vault = self.get_vault(vault_id)
        hits: list[VaultSearchHit]
        if self._index is not None:
            if not self._index.has_indexed_vault(vault_id):
                self.sync_index(vault_id)
            hits = self._index.search_hits(vault_id, query, tag=tag, limit=max_results)
        else:
            raw_notes = self._reader.search_notes(vault, query, max_results=max_results * 2)
            if tag:
                raw_notes = [n for n in raw_notes if tag.lower() in {t.lower() for t in n.tags}]
            hits = [
                VaultSearchHit(note=n, score=float(max_results - idx))
                for idx, n in enumerate(raw_notes[:max_results])
            ]

        if not hits:
            return []
        graph = self.build_graph(vault_id)
        return [
            VaultSearchHit(
                note=h.note,
                score=h.score,
                snippet=h.snippet,
                matched_heading=h.matched_heading,
                backlinks=graph.backlinks.get(h.note.relative_path, ()),
            )
            for h in hits
        ]

    def build_task_context(
        self,
        vault_id: str,
        prompt: str,
        *,
        max_notes: int = 3,
        max_neighbors: int = 2,
        max_chars: int = 5000,
    ) -> str | None:
        """Build bounded, secret-redacted Graph-RAG context for local LLM inference."""
        hits = self.search_vault_rich(vault_id, prompt, max_results=max_notes)
        if not hits:
            return None

        inv = self.inspect_vault(vault_id)
        by_path = {n.relative_path: n for n in inv.notes}
        by_key: dict[str, str] = {}
        for n in inv.notes:
            stem = PurePosixPath(n.relative_path.replace("\\", "/")).stem
            for key in (n.relative_path, stem, n.title, *n.aliases):
                norm = key.strip().lower()
                if norm and norm not in by_key:
                    by_key[norm] = n.relative_path

        selected: list[tuple[VaultNoteMetadata, str, str]] = []
        seen_paths: set[str] = set()
        for hit in hits:
            seen_paths.add(hit.note.relative_path)
            selected.append((hit.note, "direct", hit.snippet))

        neighbor_paths: list[str] = []
        for hit in hits:
            for link in hit.note.wikilinks:
                target = by_key.get(link.strip().lower())
                if target and target not in seen_paths and target not in neighbor_paths:
                    neighbor_paths.append(target)
            for bl in hit.backlinks:
                if bl not in seen_paths and bl not in neighbor_paths:
                    neighbor_paths.append(bl)

        for rel in neighbor_paths[:max_neighbors]:
            note = by_path.get(rel)
            if note is not None:
                selected.append((note, "neighbor", ""))

        blocks: list[str] = []
        remaining = max_chars
        per_note_cap = max(600, max_chars // max(1, len(selected)))
        for note, relation, _snip in selected:
            if remaining <= 120:
                break
            raw_text = self.read_note_text_bounded(vault_id, note.relative_path, max_bytes=16384)
            safe_excerpt = redact_secrets(raw_text).strip()[: min(per_note_cap, remaining)]
            tags_str = ",".join(note.tags) or "-"
            block = (
                f'[NOTE path="{note.relative_path}" title="{note.title}" '
                f'tags="{tags_str}" relation="{relation}"]\n{safe_excerpt}'
            )
            blocks.append(block)
            remaining -= len(block) + 2

        return "\n\n".join(blocks) if blocks else None

    def read_note_text_bounded(
        self,
        vault_id: str,
        relative_path: str,
        *,
        max_bytes: int = 65536,
    ) -> str:
        """Read bounded note text inside a registered vault (for internal analysis only)."""
        vault = self.get_vault(vault_id)
        return self._reader.read_note_bounded(vault, relative_path, max_bytes=max_bytes)

    def read_note_excerpt_for_host(
        self,
        vault_id: str,
        relative_path: str,
    ) -> EgressEnvelope:
        """Return bounded, redacted note excerpt only if vault opted into 'excerpts'."""
        vault = self.get_vault(vault_id)
        text = self._reader.read_note_bounded(vault, relative_path)
        return self._egress.filter_excerpt(
            vault,
            text,
            risk_class=FileRiskClass.R0,
            metadata={"vault_id": vault_id, "relative_path": relative_path},
        )
