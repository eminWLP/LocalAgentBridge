"""MCP tool handlers routed through EgressService (ADR-002 & ADR-005)."""

from __future__ import annotations

from typing import Any

from localagentbridge import __version__
from localagentbridge.application.egress_service import EgressService
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.domain.entities import ProviderHealth, ResourceSnapshot
from localagentbridge.domain.enums import ErrorCode, ProviderKind, ProviderStatus, TaskCategory
from localagentbridge.domain.errors import LABError
from localagentbridge.mcp.schemas import (
    CANONICAL_MCP_TOOLS,
    MCP_TOOL_SCHEMAS,
    validate_tool_arguments,
)


class McpToolDispatcher:
    """Executes canonical MCP tools with strict egress filtering."""

    def __init__(
        self,
        *,
        workspace_service: WorkspaceService,
        task_service: TaskService,
        egress_service: EgressService | None = None,
        searxng_configured: bool = False,
        default_model: str = "qwen3:8b",
    ) -> None:
        self._ws = workspace_service
        self._tasks = task_service
        self._egress = egress_service or EgressService()
        self._searxng_configured = searxng_configured
        self._default_model = default_model

    def list_tools(self) -> list[dict[str, Any]]:
        """Return canonical MCP tools (lab_search_web only when SearXNG is configured)."""
        tools: list[dict[str, Any]] = []
        for name in CANONICAL_MCP_TOOLS:
            if name == "lab_search_web" and not self._searxng_configured:
                continue
            tools.append(MCP_TOOL_SCHEMAS[name].to_mcp_dict())
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate and dispatch a canonical MCP tool call."""
        args = validate_tool_arguments(name, arguments)

        if name == "lab_system_status":
            return self._egress.filter_metadata(
                {
                    "version": __version__,
                    "default_provider": ProviderKind.OLLAMA.value,
                    "searxng_configured": self._searxng_configured,
                },
                provenance="lab.system_status",
            ).to_dict()

        if name == "lab_list_models":
            return self._egress.filter_metadata(
                {"models": [], "default_model": self._default_model},
                provenance="lab.list_models",
            ).to_dict()

        if name == "lab_inspect_workspace":
            ws_id = str(args["workspace_id"])
            files = self._ws.inspect_files(ws_id, max_files=int(args.get("max_files", 200)))
            return self._egress.filter_metadata(
                {
                    "workspace_id": ws_id,
                    "file_count": len(files),
                    "files": [
                        {"relative_path": f.relative_path, "size_bytes": f.size_bytes}
                        for f in files
                    ],
                },
                provenance="lab.inspect_workspace",
            ).to_dict()

        if name == "lab_delegate_task":
            ws_id = str(args["workspace_id"])
            ws = self._ws.get(ws_id)
            hint_raw = str(args.get("category_hint", TaskCategory.LOCAL_READ_ONLY.value))
            hint = (
                TaskCategory(hint_raw)
                if hint_raw in {c.value for c in TaskCategory}
                else TaskCategory.LOCAL_READ_ONLY
            )
            task = self._tasks.submit(
                workspace=ws,
                prompt=str(args["prompt"]),
                provider_health=ProviderHealth(
                    provider=ProviderKind.OLLAMA,
                    status=ProviderStatus.HEALTHY,
                    endpoint="http://127.0.0.1:11434",
                ),
                selected_model=str(args.get("model", self._default_model)),
                resources=ResourceSnapshot(ram_free_mb=4096),
                category_hint=hint,
            )
            return self._egress.filter_metadata(
                {
                    "task_id": task.task_id,
                    "status": task.status.value,
                    "category": task.decision.category.value,
                    "reason_codes": list(task.decision.reason_codes),
                },
                provenance="lab.delegate_task",
            ).to_dict()

        if name == "lab_get_task_status":
            task_id = str(args["task_id"])
            found = self._tasks.get(task_id)
            if found is None:
                raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
            return self._egress.filter_metadata(
                {
                    "task_id": found.task_id,
                    "status": found.status.value,
                    "category": found.decision.category.value,
                    "reason_codes": list(found.decision.reason_codes),
                },
                provenance="lab.get_task_status",
            ).to_dict()

        if name == "lab_get_task_result":
            task_id = str(args["task_id"])
            found = self._tasks.get(task_id)
            if found is None:
                raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
            return self._egress.filter_metadata(
                {"task_id": found.task_id, "status": found.status.value},
                provenance="lab.get_task_result",
            ).to_dict()

        if name == "lab_analyze_logs":
            ws_id = str(args["workspace_id"])
            rel = str(args["relative_path"])
            ws = self._ws.get(ws_id)
            text = self._ws.read_text(ws_id, rel)
            line_count = len(text.splitlines())
            return self._egress.filter_metadata(
                {"workspace_id": ws.workspace_id, "relative_path": rel, "line_count": line_count},
                provenance="lab.analyze_logs",
            ).to_dict()

        if name == "lab_search_web":
            if not self._searxng_configured:
                raise LABError(ErrorCode.UNCONFIGURED, "SearXNG is not configured.")
            return self._egress.filter_metadata(
                {"query": str(args["query"]), "results": []},
                provenance="lab.search_web",
            ).to_dict()

        if name == "lab_get_proposed_diff":
            task_id = str(args["task_id"])
            found = self._tasks.get(task_id)
            if found is None:
                raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
            return self._egress.filter_metadata(
                {"task_id": found.task_id, "has_proposal": False},
                provenance="lab.get_proposed_diff",
            ).to_dict()

        raise LABError(ErrorCode.NOT_FOUND, f"Unhandled MCP tool: {name!r}")
