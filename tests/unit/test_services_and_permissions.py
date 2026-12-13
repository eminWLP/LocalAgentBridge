from __future__ import annotations

from pathlib import Path

import pytest

from localagentbridge.application.routing import RoutingRequest, route_task
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.domain.entities import (
    ProviderHealth,
    ResourceSnapshot,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import (
    ErrorCode,
    Permission,
    ProviderKind,
    ProviderStatus,
    RiskLevel,
    TaskCategory,
    TaskStatus,
)
from localagentbridge.domain.errors import LABError, PolicyViolationError
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.infrastructure.monitoring.resources import collect_resource_snapshot
from localagentbridge.ports.tool import ToolSpec
from localagentbridge.tools.permissions import authorize_tool_call
from localagentbridge.tools.registry import ToolRegistry


def test_workspace_and_task_services(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    ws_service = WorkspaceService(LocalWorkspaceReader())
    ws = ws_service.register("main", str(tmp_path), read_only=True)
    assert len(ws_service.list_workspaces()) == 1
    files = ws_service.inspect_files("main")
    assert [f.relative_path for f in files] == ["app.py"]
    assert "print('ok')" in ws_service.read_text("main", "app.py")

    with pytest.raises(LABError) as exc:
        ws_service.get("missing")
    assert exc.value.code == ErrorCode.NOT_FOUND

    task_service = TaskService()
    health = ProviderHealth(
        provider=ProviderKind.OLLAMA,
        status=ProviderStatus.HEALTHY,
        endpoint="http://127.0.0.1:11434",
    )
    task = task_service.submit(
        workspace=ws,
        prompt="Explain app.py",
        provider_health=health,
        selected_model="qwen3:8b",
        resources=ResourceSnapshot(ram_free_mb=4096),
    )
    assert task.status == TaskStatus.ROUTED
    assert task_service.get(task.task_id) == task


def test_routing_rejection_and_failure_gates() -> None:
    health = ProviderHealth(
        provider=ProviderKind.OLLAMA,
        status=ProviderStatus.HEALTHY,
        endpoint="http://127.0.0.1:11434",
    )
    ws = WorkspaceRecord(workspace_id="w1", root_path="C:\\ws")

    empty_prompt = route_task(
        RoutingRequest(
            prompt="   ",
            workspace=ws,
            provider_health=health,
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
        )
    )
    assert empty_prompt.category == TaskCategory.REJECTED

    no_ws = route_task(
        RoutingRequest(
            prompt="hi",
            workspace=None,
            provider_health=health,
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
        )
    )
    assert no_ws.category == TaskCategory.REJECTED

    high_risk = route_task(
        RoutingRequest(
            prompt="refactor all",
            workspace=ws,
            provider_health=health,
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
            risk_class=RiskLevel.HIGH,
        )
    )
    assert high_risk.category == TaskCategory.HOST_AGENT_RECOMMENDED

    over_budget = route_task(
        RoutingRequest(
            prompt="hi",
            workspace=ws,
            provider_health=health,
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
            estimated_tokens=99999,
            context_budget_tokens=4096,
        )
    )
    assert over_budget.category == TaskCategory.HOST_AGENT_RECOMMENDED


def test_resource_monitor_and_tool_permissions() -> None:
    snap = collect_resource_snapshot()
    assert snap.vram_free_mb == "unknown" or isinstance(snap.vram_free_mb, int)
    assert snap.timestamp_utc

    spec_ok = ToolSpec(
        name="lab_system_status",
        version="1.0.0",
        risk_level=RiskLevel.LOW,
        required_permissions=(Permission.SYSTEM_STATUS,),
        mcp_exposed=True,
    )
    authorize_tool_call(spec_ok, via_mcp=True)

    registry = ToolRegistry()
    registry.register(spec_ok)
    assert registry.get("lab_system_status") == spec_ok
    assert registry.list_mcp_tools() == [spec_ok]

    spec_internal = ToolSpec(
        name="lab_internal_apply",
        version="1.0.0",
        risk_level=RiskLevel.HIGH,
        required_permissions=(Permission.WORKSPACE_APPLY_APPROVED_CHANGE,),
        mcp_exposed=False,
    )
    with pytest.raises(PolicyViolationError):
        authorize_tool_call(spec_internal, via_mcp=True)
