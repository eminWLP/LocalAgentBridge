from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from localagentbridge.bootstrap import build_mcp_dispatcher
from localagentbridge.cli.app import main
from localagentbridge.config.settings import AppConfig
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.obsidian import VaultNoteMetadata
from localagentbridge.infrastructure.obsidian.vault_index import ObsidianVaultIndex
from localagentbridge.infrastructure.persistence.sqlite import SqliteTaskRepository
from localagentbridge.infrastructure.providers.http_transport import HttpResponse
from localagentbridge.infrastructure.providers.ollama import OllamaProvider


class _ProposeTransport:
    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> HttpResponse:
        if url.endswith("/api/version"):
            return HttpResponse(200, json.dumps({"version": "0.5.4"}).encode("utf-8"))
        if url.endswith("/api/chat"):
            return HttpResponse(
                200,
                json.dumps(
                    {
                        "model": "qwen3:8b",
                        "message": {
                            "role": "assistant",
                            "content": "<<<FILE: hello.py>>>\nprint('patched')\n<<<END_FILE>>>",
                        },
                        "done": True,
                    }
                ).encode("utf-8"),
            )
        raise AssertionError(f"Unexpected request: {method} {url}")


def test_obsidian_fts5_index_and_mcp_propose_and_vault_logs(tmp_path: Path) -> None:
    idx = ObsidianVaultIndex(tmp_path / "vault_fts.db")
    idx.index_notes(
        "v1",
        [
            (
                VaultNoteMetadata(
                    relative_path="Notes/Bridge.md",
                    title="Bridge Design",
                    tags=("architecture",),
                    wikilinks=("Security",),
                    size_bytes=42,
                ),
                "LocalAgentBridge uses deterministic routing gates.",
            )
        ],
    )
    hits = idx.search("v1", "deterministic")
    assert len(hits) == 1
    assert hits[0].relative_path == "Notes/Bridge.md"
    idx.close()

    ws_dir = tmp_path / "ws"
    ws_dir.mkdir()
    (ws_dir / "hello.py").write_text("print('orig')\n", encoding="utf-8")

    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / "debug.md").write_text("INFO start\nERROR failed\n", encoding="utf-8")

    db_path = tmp_path / "lab.db"
    repo = SqliteTaskRepository(db_path)
    repo.save_workspace(
        WorkspaceRecord("ws-rw", str(ws_dir), read_only=False, egress_mode="excerpts"),
        kind="workspace",
    )
    repo.save_workspace(
        WorkspaceRecord("vault1", str(vault_dir), read_only=True, egress_mode="metadata"),
        kind="obsidian",
    )

    dispatcher = build_mcp_dispatcher(
        AppConfig(default_model="qwen3:8b"),
        repo,
        provider=OllamaProvider(transport=_ProposeTransport()),
        db_path=db_path,
    )

    # lab_analyze_logs works cleanly on an Obsidian vault too
    log_res = dispatcher.call_tool(
        "lab_analyze_logs",
        {"workspace_id": "vault1", "relative_path": "debug.md"},
    )
    assert log_res["payload"]["error_line_count"] == 1

    # LOCAL_PROPOSE_CHANGE parses structured file block and stages PENDING proposal
    prop = dispatcher.call_tool(
        "lab_delegate_task",
        {
            "workspace_id": "ws-rw",
            "prompt": "Update hello.py",
            "category_hint": "LOCAL_PROPOSE_CHANGE",
        },
    )
    assert prop["payload"]["proposal_staged"] is True
    task_id = prop["payload"]["task_id"]

    diff_res = dispatcher.call_tool("lab_get_proposed_diff", {"task_id": task_id})
    assert diff_res["egress_mode"] == "excerpts"
    assert "print('patched')" in diff_res["payload"]["excerpt"]
    repo.close()

    # CLI prune & export smoke test
    assert main(["--db-path", str(db_path), "prune"]) == 0
    out_json = tmp_path / "exported.json"
    assert main(["--db-path", str(db_path), "export", str(out_json)]) == 0
    assert out_json.exists()
