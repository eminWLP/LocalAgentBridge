from __future__ import annotations

import json
from pathlib import Path

import pytest

from localagentbridge.cli.app import main


def test_cli_workspace_vault_and_history_persistence(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "state" / "lab.db"
    ws_dir = tmp_path / "repo"
    ws_dir.mkdir()
    (ws_dir / "main.py").write_text("print('hello')\n", encoding="utf-8")

    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / ".obsidian").mkdir()
    (vault_dir / ".obsidian" / "secret.md").write_text("TOKEN", encoding="utf-8")
    (vault_dir / "Note.md").write_text(
        "---\ntitle: Daily Note\n---\nLinked to [[Project]] #lab\n",
        encoding="utf-8",
    )

    assert main(["--db-path", str(db_path), "workspace", "register", "proj1", str(ws_dir)]) == 0
    reg_out = json.loads(capsys.readouterr().out)
    assert reg_out["registered"] == "proj1"

    assert main(["--db-path", str(db_path), "workspace", "list"]) == 0
    list_out = json.loads(capsys.readouterr().out)
    assert len(list_out["workspaces"]) == 1

    assert main(["--db-path", str(db_path), "workspace", "inspect", "proj1"]) == 0
    insp_out = json.loads(capsys.readouterr().out)
    assert insp_out["file_count"] == 1

    assert main(["--db-path", str(db_path), "vault", "register", "v1", str(vault_dir)]) == 0
    _ = capsys.readouterr()

    assert main(["--db-path", str(db_path), "vault", "inspect", "v1"]) == 0
    v_insp = json.loads(capsys.readouterr().out)
    assert v_insp["note_count"] == 1
    assert v_insp["notes"][0]["title"] == "Daily Note"

    assert main(["--db-path", str(db_path), "vault", "search", "v1", "Project"]) == 0
    v_search = json.loads(capsys.readouterr().out)
    assert len(v_search["results"]) == 1

    assert main(["--db-path", str(db_path), "history"]) == 0
    hist = json.loads(capsys.readouterr().out)
    assert hist["tasks"] == []

    assert main(["--db-path", str(db_path), "clear-history"]) == 0
    cleared = json.loads(capsys.readouterr().out)
    assert cleared["deleted_tasks"] == 0
