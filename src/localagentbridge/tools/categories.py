"""Tool category taxonomy, shared execution context, and default registry."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from localagentbridge.application.approval_service import ApprovalService
from localagentbridge.application.egress_service import EgressService
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.vault_service import VaultService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.domain.entities import ProviderHealth, ResourceSnapshot, WorkspaceRecord
from localagentbridge.domain.enums import (
    ErrorCode,
    Permission,
    ProviderKind,
    ProviderStatus,
    RiskLevel,
)
from localagentbridge.domain.errors import LABError
from localagentbridge.ports.model_provider import ModelProvider
from localagentbridge.ports.search import SearchPort
from localagentbridge.ports.tool import ToolSpec
from localagentbridge.tools.registry import ToolRegistry


class ToolCategory(StrEnum):
    """Canonical tool categories for modular separation."""

    SYSTEM = "system"
    MODEL = "model"
    TASK = "task"
    WORKSPACE = "workspace"
    LOGS = "logs"
    SEARCH = "search"
    DIFF = "diff"


@dataclass(slots=True)
class ToolContext:
    """Dependency container passed to category-specific tool handlers."""

    workspace_service: WorkspaceService
    task_service: TaskService
    egress_service: EgressService
    provider: ModelProvider | None
    resource_collector: Callable[[], ResourceSnapshot]
    search_client: SearchPort | None
    approval_service: ApprovalService | None
    vault_service: VaultService | None
    searxng_configured: bool
    default_model: str
    registry: ToolRegistry

    def resolve_workspace_or_vault(self, target_id: str) -> tuple[WorkspaceRecord, bool]:
        """Return (record, is_obsidian_vault)."""
        try:
            return self.workspace_service.get(target_id), False
        except LABError:
            if self.vault_service is not None:
                return self.vault_service.get_vault(target_id), True
            raise

    def probe_provider_health(self) -> ProviderHealth:
        """Probe attached local model provider without raising on unavailable."""
        if self.provider is None:
            return ProviderHealth(
                provider=ProviderKind.OLLAMA,
                status=ProviderStatus.UNAVAILABLE,
                endpoint=None,
                detail="No model provider attached.",
            )
        return self.provider.health()


def build_default_tool_registry() -> ToolRegistry:
    """Register all 9 canonical MCP tools organized by category."""
    registry = ToolRegistry()
    specs = (
        ToolSpec(
            name="lab_system_status",
            version="1.0.0",
            category=ToolCategory.SYSTEM.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.SYSTEM_STATUS,),
            mcp_exposed=True,
            default_egress="metadata",
            timeout_seconds=10.0,
        ),
        ToolSpec(
            name="lab_list_models",
            version="1.0.0",
            category=ToolCategory.MODEL.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.MODEL_INFER,),
            mcp_exposed=True,
            default_egress="metadata",
            timeout_seconds=10.0,
        ),
        ToolSpec(
            name="lab_delegate_task",
            version="1.0.0",
            category=ToolCategory.TASK.value,
            risk_level=RiskLevel.MEDIUM,
            required_permissions=(
                Permission.WORKSPACE_READ,
                Permission.WORKSPACE_PROPOSE_CHANGE,
                Permission.MODEL_INFER,
            ),
            mcp_exposed=True,
            default_egress="metadata",
            timeout_seconds=120.0,
        ),
        ToolSpec(
            name="lab_get_task_status",
            version="1.0.0",
            category=ToolCategory.TASK.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.SYSTEM_STATUS,),
            mcp_exposed=True,
            default_egress="metadata",
            timeout_seconds=5.0,
        ),
        ToolSpec(
            name="lab_get_task_result",
            version="1.0.0",
            category=ToolCategory.TASK.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.WORKSPACE_READ,),
            mcp_exposed=True,
            default_egress="summary",
            timeout_seconds=5.0,
        ),
        ToolSpec(
            name="lab_inspect_workspace",
            version="1.0.0",
            category=ToolCategory.WORKSPACE.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.WORKSPACE_READ,),
            mcp_exposed=True,
            default_egress="metadata",
            timeout_seconds=15.0,
        ),
        ToolSpec(
            name="lab_analyze_logs",
            version="1.0.0",
            category=ToolCategory.LOGS.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.LOGS_READ, Permission.MODEL_INFER),
            mcp_exposed=True,
            default_egress="summary",
            timeout_seconds=30.0,
        ),
        ToolSpec(
            name="lab_search_web",
            version="1.0.0",
            category=ToolCategory.SEARCH.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.WEB_SEARCH,),
            mcp_exposed=True,
            default_egress="metadata",
            timeout_seconds=15.0,
        ),
        ToolSpec(
            name="lab_get_proposed_diff",
            version="1.0.0",
            category=ToolCategory.DIFF.value,
            risk_level=RiskLevel.LOW,
            required_permissions=(Permission.WORKSPACE_READ,),
            mcp_exposed=True,
            default_egress="excerpts",
            timeout_seconds=10.0,
        ),
    )
    for spec in specs:
        registry.register(spec)
    return registry


def ensure_tool_registered(registry: ToolRegistry, name: str) -> ToolSpec:
    """Lookup a registered ToolSpec or raise NOT_FOUND."""
    spec = registry.get(name)
    if spec is None:
        raise LABError(ErrorCode.NOT_FOUND, f"Tool {name!r} is not registered.")
    return spec
