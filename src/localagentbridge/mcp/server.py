"""MCP STDIO JSON-RPC server (SECURITY §7: stdout reserved strictly for protocol)."""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from localagentbridge import __version__
from localagentbridge.domain.errors import LABError
from localagentbridge.mcp.handlers import McpToolDispatcher

_MCP_INSTRUCTIONS = (
    "LocalAgentBridge (LAB) provides local-first tools backed by free local Ollama models "
    "(e.g. qwen3:8b) and read-only Obsidian Vaults/workspaces. "
    "For maximum efficiency: (1) use lab_inspect_workspace for bounded file/vault inventories; "
    "(2) use lab_analyze_logs before reading large logs directly (runs local error clustering "
    "and secret redaction); (3) use lab_delegate_task on Obsidian vaults for Second Brain "
    "Graph-RAG Q&A; (4) use category_hint='LOCAL_PROPOSE_CHANGE' to stage patches for human "
    "review via lab approve/apply."
)


class McpStdioServer:
    """Line-delimited JSON-RPC 2.0 STDIO server."""

    def __init__(self, dispatcher: McpToolDispatcher) -> None:
        self._dispatcher = dispatcher

    def handle_message(self, raw_line: str) -> dict[str, Any] | None:
        """Process one JSON-RPC request line and return a response dict."""
        req_id: Any = None
        try:
            msg = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            return _error_response(None, -32700, f"Parse error: {exc}")

        if not isinstance(msg, dict):
            return _error_response(None, -32600, "Invalid Request")

        req_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        if req_id is None:
            return None

        if method == "ping":
            return _ok_response(req_id, {})

        if method == "initialize":
            return _ok_response(
                req_id,
                {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "localagentbridge", "version": __version__},
                    "capabilities": {"tools": {}},
                    "instructions": _MCP_INSTRUCTIONS,
                },
            )

        if method == "tools/list":
            return _ok_response(req_id, {"tools": self._dispatcher.list_tools()})

        if method == "tools/call":
            if not isinstance(params, dict):
                return _error_response(req_id, -32602, "Invalid params")
            tool_name = str(params.get("name", ""))
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                return _error_response(req_id, -32602, "Tool arguments must be an object")
            try:
                result = self._dispatcher.call_tool(tool_name, arguments)
            except LABError as exc:
                return _error_response(req_id, -32000, f"{exc.code.value}: {exc.message}")
            return _ok_response(
                req_id,
                {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]},
            )

        return _error_response(req_id, -32601, f"Method not found: {method!r}")

    def serve(self, stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
        """Serve JSON-RPC messages from *stdin* to *stdout*."""
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout
        for line in in_stream:
            stripped = line.strip()
            if not stripped:
                continue
            response = self.handle_message(stripped)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=False) + "\n")
                out_stream.flush()


def _ok_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}
