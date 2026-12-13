from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

from localagentbridge.application.task_service import TaskService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.cli.app import main as cli_main
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.infrastructure.host_setup import (
    get_host_status,
    install_antigravity_mcp,
    install_antigravity_skill,
    install_codex_mcp,
    uninstall_host_configs,
)
from localagentbridge.mcp.handlers import McpToolDispatcher
from localagentbridge.mcp.server import McpStdioServer


def test_mcp_server_supports_ping_and_initialize_instructions(tmp_path: Path) -> None:
    ws = WorkspaceService(LocalWorkspaceReader())
    ws.register("w1", str(tmp_path))
    server = McpStdioServer(McpToolDispatcher(workspace_service=ws, task_service=TaskService()))

    init_res = server.handle_message(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    )
    assert init_res is not None
    assert "instructions" in init_res["result"]
    assert "qwen3:8b" in init_res["result"]["instructions"]

    ping_res = server.handle_message(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}))
    assert ping_res == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_host_setup_install_preserves_existing_configs_and_uninstalls(tmp_path: Path) -> None:
    ag_path = tmp_path / "mcp_config.json"
    ag_path.write_text(
        json.dumps({"mcpServers": {"existing": {"command": "node", "args": ["x.js"]}}}),
        encoding="utf-8",
    )
    cx_path = tmp_path / "config.toml"
    cx_path.write_text(
        'model = "gpt-5"\n\n[mcp_servers.node_repl]\ncommand = "npx"\nargs = ["repl"]\n',
        encoding="utf-8",
    )
    sk_path = tmp_path / "skills" / "localagentbridge" / "SKILL.md"

    install_antigravity_mcp(r"C:\LAB\.venv\Scripts\lab.exe", config_path=ag_path)
    install_codex_mcp(r"C:\LAB\.venv\Scripts\lab.exe", config_path=cx_path)
    install_antigravity_skill(skill_path=sk_path)

    assert ag_path.with_name("mcp_config.json.bak").exists()
    assert cx_path.with_name("config.toml.bak").exists()

    ag_data = json.loads(ag_path.read_text(encoding="utf-8"))
    assert "existing" in ag_data["mcpServers"]
    assert ag_data["mcpServers"]["localagentbridge"]["args"] == ["mcp-serve"]

    cx_data = tomllib.loads(cx_path.read_text(encoding="utf-8"))
    assert cx_data["model"] == "gpt-5"
    assert "node_repl" in cx_data["mcp_servers"]
    assert cx_data["mcp_servers"]["localagentbridge"]["args"] == ["mcp-serve"]

    status = get_host_status(antigravity_path=ag_path, codex_path=cx_path, skill_path=sk_path)
    assert status["antigravity"]["installed"] is True
    assert status["codex"]["installed"] is True
    assert status["antigravity_skill"]["installed"] is True

    removed = uninstall_host_configs(
        target="all", antigravity_path=ag_path, codex_path=cx_path, skill_path=sk_path
    )
    assert set(removed["removed"]) == {"antigravity", "antigravity_skill", "codex"}
    status_after = get_host_status(antigravity_path=ag_path, codex_path=cx_path, skill_path=sk_path)
    assert status_after["antigravity"]["installed"] is False
    assert status_after["codex"]["installed"] is False
    assert status_after["antigravity_skill"]["installed"] is False


def test_cli_host_status_returns_zero(capsys: Any) -> None:
    assert cli_main(["host", "status"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert "antigravity" in out
    assert "codex" in out
