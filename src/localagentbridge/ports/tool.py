"""Tool metadata and port definitions."""

from __future__ import annotations

from dataclasses import dataclass

from localagentbridge.domain.enums import Permission, RiskLevel


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Declarative metadata for a registered tool (ARCHITECTURE §6)."""

    name: str
    version: str
    risk_level: RiskLevel
    required_permissions: tuple[Permission, ...]
    mcp_exposed: bool = False
    default_egress: str = "metadata"
    timeout_seconds: float = 15.0
    category: str = "general"
