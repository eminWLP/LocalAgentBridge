"""Permission policy for LAB tools (ARCHITECTURE §6.1)."""

from __future__ import annotations

from localagentbridge.domain.enums import ErrorCode, Permission
from localagentbridge.domain.errors import PolicyViolationError
from localagentbridge.ports.tool import ToolSpec

MCP_FORBIDDEN_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.APPROVAL_WRITE,
        Permission.WORKSPACE_APPLY_APPROVED_CHANGE,
    }
)


def authorize_tool_call(spec: ToolSpec, *, via_mcp: bool) -> None:
    """Enforce that MCP callers never invoke approval or apply permissions."""
    if via_mcp:
        if not spec.mcp_exposed:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Tool {spec.name!r} is not exposed over MCP.",
            )
        forbidden = MCP_FORBIDDEN_PERMISSIONS.intersection(spec.required_permissions)
        if forbidden:
            names = ", ".join(sorted(p.value for p in forbidden))
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Tool {spec.name!r} requires forbidden MCP permissions: {names}.",
            )
