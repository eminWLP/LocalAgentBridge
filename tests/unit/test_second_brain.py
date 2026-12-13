from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from localagentbridge.application.vault_service import VaultService
from localagentbridge.cli.app import main as cli_main
from localagentbridge.infrastructure.obsidian.vault_index import ObsidianVaultIndex
from localagentbridge.infrastructure.obsidian.vault_reader import (
    LocalObsidianVaultReader,
    extract_note_metadata,
)


def test_multiline_yaml_unicode_tags_headings_and_url_exclusion() -> None:
    md = (
        "---\n"
        "title: Mimari Notları\n"
        "tags:\n"
        "  - mimari\n"
        "  - !!python/object/apply:os.system\n"
        "  - yerel-ai\n"
        "aliases:\n"
        "  - LAB Mimari\n"
        "---\n"
        "# Genel Bakış\n"
        "Detaylar https://example.com#anchor ve #123 değil, ama #türkçe-not geçerli.\n"
        "```python\n# code comment heading\n```\n"
        "## Güvenlik\n"
        "Bağlantı: [[Güvenlik Modeli]]\n"
    )
    meta = extract_note_metadata("Mimari.md", md, size_bytes=len(md))
    assert meta.title == "Mimari Notları"
    assert "mimari" in meta.tags
    assert "yerel-ai" in meta.tags
    assert "türkçe-not" in meta.tags
    assert "anchor" not in meta.tags
    assert "123" not in meta.tags
    assert not any("!!" in t for t in meta.tags)
    assert meta.aliases == ("LAB Mimari",)
    assert meta.headings == ("Genel Bakış", "Güvenlik")
    assert meta.content_sha256


def test_fts5_bm25_or_relaxation_chunks_and_incremental_skip(tmp_path: Path) -> None:
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / "Architecture.md").write_text(
        "---\ntitle: Bridge Architecture\ntags: [arch, security]\n---\n"
        "# Routing\nDeterministic gates route tasks locally.\n\n"
        "# Storage\nSQLite WAL stores history.\n",
        encoding="utf-8",
    )
    (vault_dir / "Cooking.md").write_text(
        "# Pasta\nBoil water for 10 minutes.\n",
        encoding="utf-8",
    )

    idx = ObsidianVaultIndex(tmp_path / "idx.db")
    svc = VaultService(LocalObsidianVaultReader(), index=idx)
    svc.register_vault("v1", str(vault_dir))

    indexed, skipped = svc.sync_index("v1")
    assert indexed == 2
    assert skipped == 0

    # Second sync skips unchanged files via SHA-256
    indexed2, skipped2 = svc.sync_index("v1")
    assert indexed2 == 0
    assert skipped2 == 2

    # Natural-language query with extra words triggers AND -> OR relaxation
    hits = svc.search_vault_rich("v1", "How do deterministic gates route tasks in bridge?")
    assert hits
    assert hits[0].note.relative_path == "Architecture.md"
    assert hits[0].score > 0

    # Tag filter works
    tagged = svc.search_vault_rich("v1", "gates", tag="security")
    assert len(tagged) == 1
    assert tagged[0].note.relative_path == "Architecture.md"
    idx.close()


def test_knowledge_graph_and_graph_rag_context_redacts_secrets(tmp_path: Path) -> None:
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / "Hub.md").write_text(
        "---\ntitle: Core Hub\naliases: [HubAlias]\n---\n# Overview\nCentral project hub.\n",
        encoding="utf-8",
    )
    (vault_dir / "ChildA.md").write_text(
        "# Child A\nLinks to [[HubAlias]] and [[NeighborConfig]].\n",
        encoding="utf-8",
    )
    (vault_dir / "NeighborConfig.md").write_text(
        "# Neighbor\napi_key=supersecret999\nDetails about Hub.\n",
        encoding="utf-8",
    )
    (vault_dir / "Orphan.md").write_text("# Lonely\nNo links here.\n", encoding="utf-8")

    idx = ObsidianVaultIndex(tmp_path / "graph.db")
    svc = VaultService(LocalObsidianVaultReader(), index=idx)
    svc.register_vault("vg", str(vault_dir))

    graph = svc.build_graph("vg")
    assert graph.note_count == 4
    assert graph.edge_count == 2
    assert graph.hub_notes[0] == ("Hub.md", 1)
    assert "Orphan.md" in graph.orphan_notes

    ctx = svc.build_task_context("vg", "Child A", max_notes=1, max_neighbors=2)
    assert ctx is not None
    assert 'path="ChildA.md"' in ctx
    assert 'relation="neighbor"' in ctx
    assert "supersecret999" not in ctx
    assert "[REDACTED]" in ctx
    idx.close()


def test_cli_vault_graph_and_search(tmp_path: Path, capsys: Any) -> None:
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / "Alpha.md").write_text("# Alpha\nSee [[Beta]] #core\n", encoding="utf-8")
    (vault_dir / "Beta.md").write_text("# Beta\nCore target #core\n", encoding="utf-8")
    db_path = tmp_path / "lab.db"

    assert cli_main(["--db-path", str(db_path), "vault", "register", "vcli", str(vault_dir)]) == 0
    capsys.readouterr()

    assert cli_main(["--db-path", str(db_path), "vault", "index", "vcli"]) == 0
    idx_out = json.loads(capsys.readouterr().out)
    assert idx_out["notes_indexed"] == 2

    assert cli_main(["--db-path", str(db_path), "vault", "graph", "vcli", "--note", "Beta.md"]) == 0
    graph_out = json.loads(capsys.readouterr().out)
    assert graph_out["edge_count"] == 1
    assert graph_out["note_backlinks"] == ["Alpha.md"]

    assert (
        cli_main(["--db-path", str(db_path), "vault", "search", "vcli", "target", "--tag", "core"])
        == 0
    )
    search_out = json.loads(capsys.readouterr().out)
    assert search_out["results"][0]["relative_path"] == "Beta.md"
