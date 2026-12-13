from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from localagentbridge.application.task_service import TaskService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.mcp.handlers import McpToolDispatcher
from localagentbridge.mcp.schemas import CANONICAL_MCP_TOOLS, validate_tool_arguments
from localagentbridge.mcp.server import McpStdioServer
from localagentbridge.ports.search import SearchResultDTO


class _StubSearch:
    def __init__(self, enabled: bool) -> None:
        self._enabled = enabled

    @property
    def is_configured(self) -> bool:
        return self._enabled

    def search(self, query: str, *, max_results: int = 5) -> list[SearchResultDTO]:
        return [
            SearchResultDTO(
                title=f"Result for {query}",
                url="https://example.org",
                snippet="ok",
                engine="stub",
            )
        ][:max_results]


def _make_dispatcher(tmp_path: Path, *, searxng: bool = True) -> McpToolDispatcher:
    ws_svc = WorkspaceService(LocalWorkspaceReader())
    ws_svc.register("ws1", str(tmp_path), read_only=True, egress_mode="metadata")
    return McpToolDispatcher(
        workspace_service=ws_svc,
        task_service=TaskService(),
        search_client=_StubSearch(searxng) if searxng else None,
        searxng_configured=searxng,
    )


def test_mcp_tool_list_matches_canonical_set(tmp_path: Path) -> None:
    dispatcher_with_search = _make_dispatcher(tmp_path, searxng=True)
    names = tuple(t["name"] for t in dispatcher_with_search.list_tools())
    assert names == CANONICAL_MCP_TOOLS

    dispatcher_no_search = _make_dispatcher(tmp_path, searxng=False)
    names_no_search = tuple(t["name"] for t in dispatcher_no_search.list_tools())
    assert "lab_search_web" not in names_no_search
    assert len(names_no_search) == 8


def test_mcp_has_no_approval_apply_shell_test_or_model_mutation_tools(tmp_path: Path) -> None:
    dispatcher = _make_dispatcher(tmp_path, searxng=True)
    names = {t["name"] for t in dispatcher.list_tools()}
    forbidden_substrings = (
        "approve",
        "reject",
        "apply",
        "shell",
        "exec",
        "test",
        "pull",
        "push",
        "create",
        "copy",
        "delete",
        "register_workspace",
    )
    for name in names:
        for bad in forbidden_substrings:
            assert bad not in name


def test_mcp_rejects_unknown_fields() -> None:
    with pytest.raises(LABError) as exc:
        validate_tool_arguments("lab_system_status", {"unexpected": "value"})
    assert exc.value.code == ErrorCode.INVALID_RESPONSE


def test_mcp_rejects_oversized_arguments() -> None:
    with pytest.raises(LABError) as exc:
        validate_tool_arguments(
            "lab_delegate_task",
            {"workspace_id": "ws1", "prompt": "x" * 40000},
        )
    assert exc.value.code == ErrorCode.LIMIT_EXCEEDED


def test_mcp_stdout_contains_only_protocol_messages(tmp_path: Path) -> None:
    (tmp_path / "note.txt").write_text("hello\nworld\n", encoding="utf-8")
    server = McpStdioServer(_make_dispatcher(tmp_path, searxng=False))
    req1 = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    req2 = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    req3 = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "lab_inspect_workspace", "arguments": {"workspace_id": "ws1"}},
        }
    )
    stdin = io.StringIO(f"{req1}\n{req2}\n{req3}\n")
    stdout = io.StringIO()
    server.serve(stdin=stdin, stdout=stdout)

    lines = [line for line in stdout.getvalue().splitlines() if line.strip()]
    assert len(lines) == 3
    for line in lines:
        parsed = json.loads(line)
        assert parsed["jsonrpc"] == "2.0"
        assert "id" in parsed


def test_mcp_all_canonical_handlers_enforce_metadata_egress(tmp_path: Path) -> None:
    (tmp_path / "app.log").write_text("line1\nline2\n", encoding="utf-8")
    dispatcher = _make_dispatcher(tmp_path, searxng=True)

    status = dispatcher.call_tool("lab_system_status", {})
    assert status["egress_mode"] == "metadata"

    models = dispatcher.call_tool("lab_list_models", {})
    assert models["egress_mode"] == "metadata"

    delegated = dispatcher.call_tool(
        "lab_delegate_task",
        {"workspace_id": "ws1", "prompt": "Summarize app.log"},
    )
    task_id = delegated["payload"]["task_id"]
    assert delegated["egress_mode"] == "metadata"

    assert (
        dispatcher.call_tool("lab_get_task_status", {"task_id": task_id})["egress_mode"]
        == "metadata"
    )
    assert (
        dispatcher.call_tool("lab_get_task_result", {"task_id": task_id})["egress_mode"]
        == "metadata"
    )
    assert (
        dispatcher.call_tool("lab_get_proposed_diff", {"task_id": task_id})["egress_mode"]
        == "metadata"
    )

    logs = dispatcher.call_tool(
        "lab_analyze_logs",
        {"workspace_id": "ws1", "relative_path": "app.log"},
    )
    assert logs["payload"]["line_count"] == 2

    search = dispatcher.call_tool("lab_search_web", {"query": "localagentbridge"})
    assert search["egress_mode"] == "metadata"

    tools_by_name = {t["name"]: t for t in dispatcher.list_tools()}
    inspect_schema = tools_by_name["lab_inspect_workspace"]["inputSchema"]
    assert inspect_schema["properties"]["max_files"]["type"] == "integer"
