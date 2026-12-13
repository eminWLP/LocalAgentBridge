from __future__ import annotations

from pathlib import Path

import pytest

from localagentbridge.application.vault_service import VaultService
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import PathSafetyError, PolicyViolationError
from localagentbridge.infrastructure.obsidian.vault_reader import LocalObsidianVaultReader


def test_obsidian_vault_extracts_metadata_and_excludes_dot_obsidian(tmp_path: Path) -> None:
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "plugins.md").write_text("SECRET_PLUGIN_TOKEN", encoding="utf-8")
    (tmp_path / ".env").write_text("API_KEY=1234", encoding="utf-8")

    (tmp_path / "Architecture.md").write_text(
        "---\ntitle: LAB Architecture\ntags: [arch, !!python/object/apply:os.system]\n---\n"
        "See [[Security Model]] and [[Routing#Gates|Gates]] #local-first\n",
        encoding="utf-8",
    )

    svc = VaultService(LocalObsidianVaultReader())
    svc.register_vault("notes", str(tmp_path), egress_mode="metadata")

    inv = svc.inspect_vault("notes")
    assert inv.note_count == 1
    note = inv.notes[0]
    assert note.title == "LAB Architecture"
    assert "Security Model" in note.wikilinks
    assert "Routing" in note.wikilinks
    assert "local-first" in note.tags

    # Metadata egress never leaks note body
    host_env = svc.inspect_vault_for_host("notes")
    assert host_env.egress_mode == "metadata"
    assert "See [[Security Model]]" not in str(host_env.to_dict())

    # Excerpts refused by default
    with pytest.raises(PolicyViolationError):
        svc.read_note_excerpt_for_host("notes", "Architecture.md")

    # .obsidian/** and traversal denied
    with pytest.raises(PathSafetyError) as exc:
        svc.get_vault("notes")
        LocalObsidianVaultReader().read_note_bounded(
            svc.get_vault("notes"),
            ".obsidian/plugins.md",
        )
    assert exc.value.code == ErrorCode.EXCLUSION_DENIED


def test_obsidian_vault_search_and_opt_in_excerpt_redaction(tmp_path: Path) -> None:
    (tmp_path / "SetupGuide.md").write_text(
        "# Setup\napi_key=myverysecretvalue123\nKeyword: obsidian-bridge\n",
        encoding="utf-8",
    )
    svc = VaultService(LocalObsidianVaultReader())
    svc.register_vault("v2", str(tmp_path), egress_mode="excerpts")

    hits = svc.search_vault("v2", "obsidian-bridge")
    assert len(hits) == 1
    assert hits[0].relative_path == "SetupGuide.md"

    excerpt = svc.read_note_excerpt_for_host("v2", "SetupGuide.md")
    assert excerpt.egress_mode == "excerpts"
    assert "myverysecretvalue123" not in excerpt.payload["excerpt"]
    assert "[REDACTED]" in excerpt.payload["excerpt"]


def test_obsidian_vault_parses_utf8_bom_frontmatter(tmp_path: Path) -> None:
    (tmp_path / "BomNote.md").write_text(
        "\ufeff---\ntitle: Türkçe Not\ntags: [genel, mimari]\n---\nİçerik #bom\n",
        encoding="utf-8",
    )
    svc = VaultService(LocalObsidianVaultReader())
    svc.register_vault("v-bom", str(tmp_path), egress_mode="metadata")
    inv = svc.inspect_vault("v-bom")
    assert inv.note_count == 1
    note = inv.notes[0]
    assert note.title == "Türkçe Not"
    assert "genel" in note.tags
    assert "mimari" in note.tags
    assert "bom" in note.tags
