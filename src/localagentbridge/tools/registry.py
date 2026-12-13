"""Central tool registry (ARCHITECTURE §6)."""

from __future__ import annotations

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import PolicyViolationError
from localagentbridge.ports.tool import ToolSpec
from localagentbridge.tools.permissions import MCP_FORBIDDEN_PERMISSIONS


class ToolRegistry:
    """Registry of declared LAB tools."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.mcp_exposed and MCP_FORBIDDEN_PERMISSIONS.intersection(spec.required_permissions):
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Cannot register MCP-exposed tool {spec.name!r} with forbidden permissions.",
            )
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list_mcp_tools(self) -> list[ToolSpec]:
        return [spec for spec in self._tools.values() if spec.mcp_exposed]

    def list_all(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def list_by_category(self, category: str) -> list[ToolSpec]:
        return [spec for spec in self._tools.values() if spec.category == category]
