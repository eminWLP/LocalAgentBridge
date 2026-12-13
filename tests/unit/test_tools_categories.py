from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from localagentbridge.application.task_service import TaskService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.cli.app import main as cli_main
from localagentbridge.domain.enums import Permission, RiskLevel
from localagentbridge.domain.errors import PolicyViolationError
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.infrastructure.monitoring import resources as res_mod
from localagentbridge.mcp.handlers import McpToolDispatcher
from localagentbridge.mcp.schemas import CANONICAL_MCP_TOOLS
from localagentbridge.ports.tool import ToolSpec
from localagentbridge.tools.categories import ToolCategory, build_default_tool_registry
from localagentbridge.tools.diff_tools import compute_diff_stats
from localagentbridge.tools.log_tools import analyze_log_text
from localagentbridge.tools.permissions import authorize_tool_call


def test_default_registry_covers_all_canonical_tools_and_categories() -> None:
    registry = build_default_tool_registry()
    all_specs = registry.list_all()
    assert {spec.name for spec in all_specs} == set(CANONICAL_MCP_TOOLS)
    categories_present = {spec.category for spec in all_specs}
    assert categories_present == {cat.value for cat in ToolCategory}
    assert len(registry.list_by_category(ToolCategory.TASK.value)) == 3


def test_authorize_tool_call_blocks_forbidden_mcp_permissions() -> None:
    bad_spec = ToolSpec(
        name="bad_approve",
        version="1.0.0",
        risk_level=RiskLevel.HIGH,
        required_permissions=(Permission.APPROVAL_WRITE,),
        mcp_exposed=True,
    )
    try:
        authorize_tool_call(bad_spec, via_mcp=True)
    except PolicyViolationError:
        pass
    else:
        raise AssertionError("Expected PolicyViolationError for APPROVAL_WRITE over MCP")


def test_nvidia_vram_probe_handles_present_and_missing(monkeypatch: Any) -> None:
    monkeypatch.setattr(res_mod.shutil, "which", lambda _name: "nvidia-smi")
    monkeypatch.setattr(
        res_mod.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=0, stdout="6144\n", stderr=""
        ),
    )
    assert res_mod._read_nvidia_free_vram_mb() == 6144

    monkeypatch.setattr(res_mod.shutil, "which", lambda _name: None)
    assert res_mod._read_nvidia_free_vram_mb() == "unknown"


def test_analyze_log_text_clusters_errors_and_redacts_secrets() -> None:
    sample = "\n".join(
        [
            "2026-12-13T10:00:00Z INFO startup complete",
            "2026-12-13T10:01:00Z WARNING slow query 120ms",
            "2026-12-13T10:02:00Z ERROR token=sk-1234567890abcdef failed request 42",
            "2026-12-13T10:03:00Z ERROR token=sk-9999999999abcdef failed request 99",
            "2026-12-13T10:04:00Z CRITICAL disk full",
        ]
    )
    parsed = analyze_log_text(sample)
    assert parsed["line_count"] == 5
    assert parsed["error_line_count"] == 3
    assert parsed["severity_counts"] == {"critical": 1, "error": 2, "warning": 1, "info": 1}
    assert parsed["first_timestamp"] == "2026-12-13T10:00:00Z"
    assert parsed["last_timestamp"] == "2026-12-13T10:04:00Z"
    top_sigs = parsed["top_error_signatures"]
    assert top_sigs[0]["count"] == 2
    assert "sk-" not in top_sigs[0]["signature"]


def test_workspace_inspection_and_diff_stats(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("print('a')\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("print('bb')\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Hi\n", encoding="utf-8")

    ws_service = WorkspaceService(LocalWorkspaceReader())
    ws_service.register("w1", str(tmp_path))
    dispatcher = McpToolDispatcher(workspace_service=ws_service, task_service=TaskService())

    res = dispatcher.call_tool("lab_inspect_workspace", {"workspace_id": "w1"})
    payload = res["payload"]
    assert payload["file_count"] == 3
    assert payload["extension_breakdown"][".py"] == 2
    assert payload["extension_breakdown"][".md"] == 1
    assert payload["total_bytes"] > 0

    diff_stats = compute_diff_stats("--- a.py\n+++ a.py\n@@ -1 +1,2 @@\n-old\n+new1\n+new2\n", 1)
    assert diff_stats == {"files_changed": 1, "lines_added": 2, "lines_removed": 1}


def test_cli_tools_list_and_filter(capsys: Any) -> None:
    assert cli_main(["tools", "list"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["tool_count"] == 9

    assert cli_main(["tools", "list", "--category", "logs"]) == 0
    filtered = json.loads(capsys.readouterr().out)
    assert filtered["tool_count"] == 1
    assert filtered["tools"][0]["name"] == "lab_analyze_logs"
