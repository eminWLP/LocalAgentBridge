"""MCP tool dispatcher routing through ToolRegistry, policy checks, and category handlers."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from localagentbridge.application.approval_service import ApprovalService
from localagentbridge.application.egress_service import EgressService
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.vault_service import VaultService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.domain.entities import ResourceSnapshot
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError
from localagentbridge.mcp.schemas import (
    CANONICAL_MCP_TOOLS,
    MCP_TOOL_SCHEMAS,
    validate_tool_arguments,
)
from localagentbridge.ports.model_provider import ModelProvider
from localagentbridge.ports.search import SearchPort
from localagentbridge.tools.categories import (
    ToolContext,
    build_default_tool_registry,
    ensure_tool_registered,
)
from localagentbridge.tools.diff_tools import handle_get_proposed_diff
from localagentbridge.tools.log_tools import handle_analyze_logs
from localagentbridge.tools.model_tools import handle_list_models
from localagentbridge.tools.permissions import authorize_tool_call
from localagentbridge.tools.registry import ToolRegistry
from localagentbridge.tools.search_tools import handle_search_web
from localagentbridge.tools.system_tools import handle_system_status
from localagentbridge.tools.task_tools import (
    handle_delegate_task,
    handle_get_task_result,
    handle_get_task_status,
)
from localagentbridge.tools.workspace_tools import handle_inspect_workspace

ToolHandler = Callable[[ToolContext, dict[str, Any]], dict[str, Any]]

_CATEGORY_HANDLERS: dict[str, ToolHandler] = {
    "lab_system_status": handle_system_status,
    "lab_list_models": handle_list_models,
    "lab_delegate_task": handle_delegate_task,
    "lab_get_task_status": handle_get_task_status,
    "lab_get_task_result": handle_get_task_result,
    "lab_inspect_workspace": handle_inspect_workspace,
    "lab_analyze_logs": handle_analyze_logs,
    "lab_search_web": handle_search_web,
    "lab_get_proposed_diff": handle_get_proposed_diff,
}


class McpToolDispatcher:
    """Executes canonical MCP tools with registry auth, egress filtering, and audit logs."""

    def __init__(
        self,
        *,
        workspace_service: WorkspaceService,
        task_service: TaskService,
        egress_service: EgressService | None = None,
        provider: ModelProvider | None = None,
        resource_collector: Callable[[], ResourceSnapshot] | None = None,
        search_client: SearchPort | None = None,
        approval_service: ApprovalService | None = None,
        vault_service: VaultService | None = None,
        searxng_configured: bool = False,
        default_model: str = "qwen3:8b",
        registry: ToolRegistry | None = None,
    ) -> None:
        self._registry = registry or build_default_tool_registry()
        self._searxng_configured = (
            search_client.is_configured if search_client is not None else searxng_configured
        )
        self._ctx = ToolContext(
            workspace_service=workspace_service,
            task_service=task_service,
            egress_service=egress_service or EgressService(),
            provider=provider,
            resource_collector=resource_collector
            or (lambda: ResourceSnapshot(ram_free_mb="unknown", vram_free_mb="unknown")),
            search_client=search_client,
            approval_service=approval_service,
            vault_service=vault_service,
            searxng_configured=self._searxng_configured,
            default_model=default_model,
            registry=self._registry,
        )

    def list_tools(self) -> list[dict[str, Any]]:
        """Return canonical MCP tools (lab_search_web only when SearXNG is configured)."""
        tools: list[dict[str, Any]] = []
        for name in CANONICAL_MCP_TOOLS:
            if name == "lab_search_web" and not self._searxng_configured:
                continue
            tools.append(MCP_TOOL_SCHEMAS[name].to_mcp_dict())
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate, authorize, and dispatch a canonical MCP tool call."""
        started = time.monotonic()
        status = "ok"
        egress_mode = "metadata"
        try:
            response = self._dispatch_tool(name, arguments)
            egress_mode = str(response.get("egress_mode", "metadata"))
            return response
        except Exception:
            status = "error"
            raise
        finally:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            logging.getLogger("localagentbridge.audit").info(
                "mcp.tool=%s status=%s egress_mode=%s duration_ms=%d",
                name,
                status,
                egress_mode,
                elapsed_ms,
            )

    def _dispatch_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        args = validate_tool_arguments(name, arguments)
        spec = ensure_tool_registered(self._registry, name)
        authorize_tool_call(spec, via_mcp=True)
        handler = _CATEGORY_HANDLERS.get(name)
        if handler is None:
            raise LABError(ErrorCode.NOT_FOUND, f"Unhandled MCP tool: {name!r}")
        return handler(self._ctx, args)
