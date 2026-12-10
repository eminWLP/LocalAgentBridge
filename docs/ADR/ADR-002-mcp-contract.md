# ADR-002: MCP tool contract

- **Status:** Proposed
- **Date:** 2026-12-10
- **Owner decision:** Approve the tool set.

## Context

Tool names differed between the archived constitution and PRD 0.2.0. Some documents described a propose tool and an approval-related tool. Exposing approval, apply, shell or model-mutation operations through MCP would let a model or host approve changes or run commands.

## Decision

Exposed tools (canonical, PRD §8):

1. `lab_system_status`
2. `lab_list_models`
3. `lab_delegate_task`
4. `lab_get_task_status`
5. `lab_get_task_result`
6. `lab_inspect_workspace`
7. `lab_analyze_logs`
8. `lab_search_web` (only when SearXNG is configured)
9. `lab_get_proposed_diff`

Never exposed, under any configuration: approve, reject, apply, workspace registration, shell or process execution, test execution, model pull, create, copy, push or delete, configuration writes, and arbitrary file reads.

Retired names, which must not appear in non-archived documents: `lab_get_system_status`, `lab_inspect_project`, `lab_review_code`, `lab_propose_changes`, `lab_get_diff`.

Each tool declares its egress mode (ADR-005). Proposal generation is requested through `lab_delegate_task` with the category `LOCAL_PROPOSE_CHANGE`. Schemas are defined in `mcp/schemas.py` in Sprint 3 and reviewed against this ADR. Adding, removing or renaming a tool requires a new ADR.

## Consequences

Host configuration uses these names only. Tests fail if the exposed set differs from this list.

## Verification

- `test_mcp_tool_list_matches_canonical_set`
- `test_mcp_has_no_approval_apply_shell_test_or_model_mutation_tools`
