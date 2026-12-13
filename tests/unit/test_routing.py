from __future__ import annotations

import ast
from pathlib import Path

import pytest

from localagentbridge.application.routing import RoutingRequest, route_task
from localagentbridge.domain.entities import (
    ProviderHealth,
    ResourceSnapshot,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import (
    Permission,
    ProviderKind,
    ProviderStatus,
    RiskLevel,
    TaskCategory,
)
from localagentbridge.domain.errors import PolicyViolationError
from localagentbridge.ports.tool import ToolSpec
from localagentbridge.tools.registry import ToolRegistry


def _healthy_provider() -> ProviderHealth:
    return ProviderHealth(
        provider=ProviderKind.OLLAMA,
        status=ProviderStatus.HEALTHY,
        endpoint="http://127.0.0.1:11434",
        version="0.5.1",
    )


def _workspace(*, read_only: bool = True) -> WorkspaceRecord:
    return WorkspaceRecord(workspace_id="ws1", root_path="C:\\ws", read_only=read_only)


def test_routing_local_read_only_passes_all_gates() -> None:
    decision = route_task(
        RoutingRequest(
            prompt="Summarize README.md",
            workspace=_workspace(read_only=True),
            provider_health=_healthy_provider(),
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096, vram_free_mb=4096),
        )
    )
    assert decision.category == TaskCategory.LOCAL_READ_ONLY
    assert decision.reason_codes == ("ALL_GATES_PASSED",)
    assert len(decision.gate_results) == 8


def test_routing_unknown_resources_routes_to_host_recommended() -> None:
    decision = route_task(
        RoutingRequest(
            prompt="Explain module",
            workspace=_workspace(),
            provider_health=_healthy_provider(),
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb="unknown", vram_free_mb="unknown"),
        )
    )
    assert decision.category == TaskCategory.HOST_AGENT_RECOMMENDED
    assert "INSUFFICIENT_RESOURCES" in decision.reason_codes


def test_routing_propose_change_on_readonly_workspace_blocked() -> None:
    decision = route_task(
        RoutingRequest(
            prompt="Fix typo",
            workspace=_workspace(read_only=True),
            provider_health=_healthy_provider(),
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
            category_hint=TaskCategory.LOCAL_PROPOSE_CHANGE,
        )
    )
    assert decision.category == TaskCategory.HOST_AGENT_RECOMMENDED
    assert "WORKSPACE_READ_ONLY" in decision.reason_codes


def test_tool_registry_blocks_mcp_approval_permission() -> None:
    registry = ToolRegistry()
    with pytest.raises(PolicyViolationError):
        registry.register(
            ToolSpec(
                name="lab_approve",
                version="1.0.0",
                risk_level=RiskLevel.HIGH,
                required_permissions=(Permission.APPROVAL_WRITE,),
                mcp_exposed=True,
            )
        )


def test_architecture_import_boundaries() -> None:
    """Verify domain/, application/, mcp/, and desktop/ never import infrastructure/."""
    src_root = Path(__file__).resolve().parents[2] / "src" / "localagentbridge"
    for layer in ("domain", "application", "mcp", "desktop"):
        for py_file in (src_root / layer).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert "infrastructure" not in alias.name, py_file
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert "infrastructure" not in node.module, py_file
