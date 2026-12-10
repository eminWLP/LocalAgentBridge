# ADR-003: Shell and test execution scope

- **Status:** Proposed
- **Date:** 2026-12-10
- **Owner decision:** D6.

## Context

The archived constitution allowed an opt-in shell (its §7.4) and required "Run tests" in the MVP end-to-end Scenario C. Other documents forbid generic shell execution. Running a project's tests executes its code, including `conftest.py`, `setup.py`, package scripts and build hooks. An allowlist of arguments does not prevent this.

## Decision

- MVP has no generic shell, no `run_shell`, no process-execution tool, no test runner, and no package-manager execution by LAB.
- Scenario C is reworded. The user runs the tests outside LAB and may record the outcome manually. LAB stores that record as user-supplied. It is not a result that LAB verified.
- A test runner may be considered only after a new Accepted ADR. That ADR must specify:
  - explicit per-project trust;
  - isolated execution (a separate OS account, AppContainer or a container);
  - network disabled;
  - a scrubbed environment;
  - no shell, and fixed executables with argument schemas;
  - timeouts and output caps;
  - process-tree termination;
  - explicit per-run approval by the user;
  - a test plan.

## Consequences

No feature in Sprints 0 to 8 depends on running project code. The approval view's test-results field shows user-supplied results only.

## Verification

- `test_mcp_has_no_approval_apply_shell_test_or_model_mutation_tools`
- A repository search for shell-tool names, which must find none outside negated statements.
