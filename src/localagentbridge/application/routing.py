"""Deterministic 8-gate router (ADR-001 & ARCHITECTURE §5.2)."""

from __future__ import annotations

from dataclasses import dataclass

from localagentbridge.domain.entities import (
    GateResult,
    ProviderHealth,
    ResourceSnapshot,
    RoutingDecision,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import ProviderStatus, RiskLevel, TaskCategory

VALID_EGRESS_MODES: frozenset[str] = frozenset({"metadata", "summary", "excerpts"})


@dataclass(frozen=True, slots=True)
class RoutingRequest:
    """Inputs evaluated by the deterministic router."""

    prompt: str
    workspace: WorkspaceRecord | None
    provider_health: ProviderHealth | None
    selected_model: str | None
    resources: ResourceSnapshot
    category_hint: TaskCategory = TaskCategory.LOCAL_READ_ONLY
    risk_class: RiskLevel = RiskLevel.LOW
    estimated_tokens: int = 512
    context_budget_tokens: int = 4096
    max_prompt_chars: int = 16000
    min_ram_mb: int = 1024


def route_task(req: RoutingRequest) -> RoutingDecision:
    """Evaluate all 8 gates in order; a failed gate closes the decision."""
    gates: list[GateResult] = []
    reasons: list[str] = []

    def _close(category: TaskCategory) -> RoutingDecision:
        return RoutingDecision(
            category=category,
            reason_codes=tuple(reasons),
            gate_results=tuple(gates),
            selected_provider=(
                req.provider_health.provider.value
                if req.provider_health
                and category
                in {
                    TaskCategory.LOCAL_READ_ONLY,
                    TaskCategory.LOCAL_PROPOSE_CHANGE,
                }
                else None
            ),
            selected_model=(
                req.selected_model
                if category in {TaskCategory.LOCAL_READ_ONLY, TaskCategory.LOCAL_PROPOSE_CHANGE}
                else None
            ),
            context_budget_tokens=req.context_budget_tokens,
            risk_class=req.risk_class,
        )

    # Gate 1: Request validation
    if not req.prompt.strip() or len(req.prompt) > req.max_prompt_chars:
        gates.append(
            GateResult("request_validation", False, "INVALID_REQUEST", "Prompt empty or oversized.")
        )
        reasons.append("INVALID_REQUEST")
        return _close(TaskCategory.REJECTED)
    gates.append(GateResult("request_validation", True, "REQUEST_OK"))

    # Gate 2: Workspace registration & permission
    if req.workspace is None:
        gates.append(
            GateResult("workspace_permission", False, "WORKSPACE_UNREGISTERED", "No workspace.")
        )
        reasons.append("WORKSPACE_UNREGISTERED")
        return _close(TaskCategory.REJECTED)
    if req.category_hint == TaskCategory.LOCAL_PROPOSE_CHANGE and req.workspace.read_only:
        gates.append(
            GateResult(
                "workspace_permission",
                False,
                "WORKSPACE_READ_ONLY",
                "Proposal requested on read-only workspace.",
            )
        )
        reasons.append("WORKSPACE_READ_ONLY")
        return _close(TaskCategory.HOST_AGENT_RECOMMENDED)
    gates.append(GateResult("workspace_permission", True, "WORKSPACE_OK"))

    # Gate 3: Sensitive-data policy
    if req.workspace.egress_mode not in VALID_EGRESS_MODES:
        gates.append(GateResult("sensitive_data_policy", False, "INVALID_EGRESS_MODE"))
        reasons.append("INVALID_EGRESS_MODE")
        return _close(TaskCategory.REJECTED)
    gates.append(GateResult("sensitive_data_policy", True, "EGRESS_POLICY_OK"))

    # Gate 4: Risk classification
    if req.risk_class == RiskLevel.HIGH:
        gates.append(GateResult("risk_classification", False, "HIGH_RISK_HOST_RECOMMENDED"))
        reasons.append("HIGH_RISK_HOST_RECOMMENDED")
        return _close(TaskCategory.HOST_AGENT_RECOMMENDED)
    gates.append(GateResult("risk_classification", True, "RISK_ACCEPTABLE"))

    # Gate 5: Model availability
    if (
        req.provider_health is None
        or req.provider_health.status != ProviderStatus.HEALTHY
        or not req.selected_model
    ):
        gates.append(GateResult("model_availability", False, "MODEL_UNAVAILABLE"))
        reasons.append("MODEL_UNAVAILABLE")
        return _close(TaskCategory.HOST_AGENT_RECOMMENDED)
    gates.append(GateResult("model_availability", True, "MODEL_AVAILABLE"))

    # Gate 6: Context budget
    if req.estimated_tokens > req.context_budget_tokens:
        gates.append(GateResult("context_budget", False, "CONTEXT_BUDGET_EXCEEDED"))
        reasons.append("CONTEXT_BUDGET_EXCEEDED")
        return _close(TaskCategory.HOST_AGENT_RECOMMENDED)
    gates.append(GateResult("context_budget", True, "CONTEXT_BUDGET_OK"))

    # Gate 7: Resource status ('unknown' counts as insufficient)
    if not req.resources.is_sufficient(min_ram_mb=req.min_ram_mb):
        gates.append(GateResult("resource_status", False, "INSUFFICIENT_RESOURCES"))
        reasons.append("INSUFFICIENT_RESOURCES")
        return _close(TaskCategory.HOST_AGENT_RECOMMENDED)
    gates.append(GateResult("resource_status", True, "RESOURCES_OK"))

    # Gate 8: Advisory hint check (cannot escalate to REJECTED or override gates)
    category = (
        TaskCategory.LOCAL_PROPOSE_CHANGE
        if req.category_hint == TaskCategory.LOCAL_PROPOSE_CHANGE
        else TaskCategory.LOCAL_READ_ONLY
    )
    gates.append(GateResult("advisory_classifier", True, "LOCAL_ROUTING_APPROVED"))
    reasons.append("ALL_GATES_PASSED")
    return _close(category)
