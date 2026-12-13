# ADR-001: Task category taxonomy and routing decision schema

- **Status:** Accepted
- **Date:** 2026-12-10
- **Owner decision:** Approve the enum.

## Context

Two category sets existed. The archived constitution used `LOCAL_PREFERRED`, `LOCAL_WITH_REVIEW` and `CLOUD_RECOMMENDED`. PRD 0.2.0 and ARCHITECTURE used `LOCAL_READ_ONLY`, `LOCAL_PROPOSE_CHANGE`, `HOST_AGENT_RECOMMENDED` and `REJECTED`. ARCHITECTURE also had a `destination` field with its own names (`LOCAL`, `HOST_RECOMMENDED`, `REJECT`).

## Decision

- One enum: `LOCAL_READ_ONLY`, `LOCAL_PROPOSE_CHANGE`, `HOST_AGENT_RECOMMENDED`, `REJECTED`.
- `RoutingDecision` fields: `category`, `reason_codes`, `gate_results`, `selected_provider`, `selected_model`, `context_budget_tokens`, `risk_class`.
- The `destination` field is removed.
- Retired names, which must not appear in non-archived documents: `LOCAL_PREFERRED`, `LOCAL_WITH_REVIEW`, `CLOUD_RECOMMENDED`, `destination`, `HOST_RECOMMENDED`, `REJECT`.
- Small bug fixes and similar work are `LOCAL_PROPOSE_CHANGE`. Their application always requires approval.
- Ambiguous or unsafe requests become `HOST_AGENT_RECOMMENDED` or `REJECTED`. A failed gate closes the decision.
- A category hint from a caller is advisory.
- No category causes a cloud API call. `HOST_AGENT_RECOMMENDED` means that the user's host agent should handle the task.

## Consequences

Routing tests are table-driven on these names. Older names are retired.

## Verification

Golden routing tests (TESTING §5) and the consistency check (TESTING §6).
