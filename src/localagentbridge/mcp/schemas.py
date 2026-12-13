"""Canonical MCP tool schemas and input validation (ADR-002)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError

MAX_MCP_ARGUMENT_BYTES = 32 * 1024

CANONICAL_MCP_TOOLS: tuple[str, ...] = (
    "lab_system_status",
    "lab_list_models",
    "lab_delegate_task",
    "lab_get_task_status",
    "lab_get_task_result",
    "lab_inspect_workspace",
    "lab_analyze_logs",
    "lab_search_web",
    "lab_get_proposed_diff",
)


@dataclass(frozen=True, slots=True)
class McpToolSchema:
    """Declarative JSON Schema for an MCP tool."""

    name: str
    description: str
    required_fields: tuple[str, ...]
    allowed_fields: frozenset[str]
    default_egress: str = "metadata"
    field_types: dict[str, str] | None = None

    def to_mcp_dict(self) -> dict[str, Any]:
        type_map = self.field_types or {}
        properties = {
            field: {"type": type_map.get(field, "string")} for field in sorted(self.allowed_fields)
        }
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": list(self.required_fields),
                "additionalProperties": False,
            },
        }


MCP_TOOL_SCHEMAS: dict[str, McpToolSchema] = {
    "lab_system_status": McpToolSchema(
        name="lab_system_status",
        description="Return provider health, application version, and resource summary.",
        required_fields=(),
        allowed_fields=frozenset(),
        default_egress="metadata",
    ),
    "lab_list_models": McpToolSchema(
        name="lab_list_models",
        description="List configured local models and capability profiles.",
        required_fields=(),
        allowed_fields=frozenset({"provider"}),
        default_egress="metadata",
    ),
    "lab_delegate_task": McpToolSchema(
        name="lab_delegate_task",
        description="Submit a bounded task for deterministic routing and local processing.",
        required_fields=("workspace_id", "prompt"),
        allowed_fields=frozenset({"workspace_id", "prompt", "category_hint", "model"}),
        default_egress="metadata",
    ),
    "lab_get_task_status": McpToolSchema(
        name="lab_get_task_status",
        description="Return task state and routing gate reasons.",
        required_fields=("task_id",),
        allowed_fields=frozenset({"task_id"}),
        default_egress="metadata",
    ),
    "lab_get_task_result": McpToolSchema(
        name="lab_get_task_result",
        description="Return structured task result subject to workspace egress.",
        required_fields=("task_id",),
        allowed_fields=frozenset({"task_id"}),
        default_egress="summary",
    ),
    "lab_inspect_workspace": McpToolSchema(
        name="lab_inspect_workspace",
        description="Return bounded workspace inventory metadata.",
        required_fields=("workspace_id",),
        allowed_fields=frozenset({"workspace_id", "max_files"}),
        default_egress="metadata",
        field_types={"max_files": "integer"},
    ),
    "lab_analyze_logs": McpToolSchema(
        name="lab_analyze_logs",
        description="Analyze selected workspace log files locally.",
        required_fields=("workspace_id", "relative_path"),
        allowed_fields=frozenset({"workspace_id", "relative_path"}),
        default_egress="summary",
    ),
    "lab_search_web": McpToolSchema(
        name="lab_search_web",
        description="Search via configured SearXNG endpoint.",
        required_fields=("query",),
        allowed_fields=frozenset({"query"}),
        default_egress="metadata",
    ),
    "lab_get_proposed_diff": McpToolSchema(
        name="lab_get_proposed_diff",
        description="Return proposal metadata; diff body only with 'excerpts' egress.",
        required_fields=("task_id",),
        allowed_fields=frozenset({"task_id"}),
        default_egress="metadata",
    ),
}


def validate_tool_arguments(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Reject unknown tools, unknown fields, missing required fields, and oversized args."""
    schema = MCP_TOOL_SCHEMAS.get(tool_name)
    if schema is None:
        raise LABError(ErrorCode.NOT_FOUND, f"Unknown MCP tool: {tool_name!r}")

    serialized = json.dumps(arguments, ensure_ascii=False).encode("utf-8")
    if len(serialized) > MAX_MCP_ARGUMENT_BYTES:
        raise LABError(
            ErrorCode.LIMIT_EXCEEDED,
            f"MCP arguments exceed {MAX_MCP_ARGUMENT_BYTES} bytes.",
        )

    unknown = set(arguments.keys()) - schema.allowed_fields
    if unknown:
        raise LABError(
            ErrorCode.INVALID_RESPONSE,
            f"Unknown argument fields for {tool_name}: {sorted(unknown)}",
        )

    missing = [f for f in schema.required_fields if f not in arguments or not arguments[f]]
    if missing:
        raise LABError(
            ErrorCode.INVALID_RESPONSE,
            f"Missing required fields for {tool_name}: {missing}",
        )

    return arguments
