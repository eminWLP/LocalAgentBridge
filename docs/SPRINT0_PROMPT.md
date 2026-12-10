# Sprint 0: Master Prompt for Codex / Antigravity

Copy the entire prompt below into the coding agent with the LocalAgentBridge repository open.

---

You are the implementation engineer for LocalAgentBridge. Your assignment is **Sprint 0 only**.

## Read first, in this order

1. `AGENTS.md`
2. `docs/ADR/ADR-000-documentation-hierarchy.md`
3. `docs/PRD.md` §5 and §10 (MVP scope and acceptance criteria)
4. `docs/ARCHITECTURE.md` §3 (package structure) and §13 (configuration)
5. `docs/SECURITY.md` §3 and §10
6. `docs/ROADMAP.md` (the Sprint 0 section)
7. `docs/TESTING.md` and `docs/DEVELOPMENT.md`

If one document conflicts with another, stop and report the conflict. Do not resolve it silently.

## Mission

Create a clean, maintainable Python repository foundation for a Windows-first local AI bridge. Do not implement any product feature beyond a minimal package and CLI skeleton.

## Required work

1. Inspect the repository and `git status`. Preserve all user changes.
2. Confirm the Python 3.12 x64 target. Choose a Windows-compatible package and lock workflow. If you choose a tool other than pip, record the decision in a new ADR (the next free number in `docs/ADR/`) and verify that it works on Windows. Do not make it mandatory silently.
3. Create `pyproject.toml` with package metadata, the Python constraint, the console entry point `lab`, a development dependency group, Ruff configuration, pytest configuration and type-checker configuration. Select dependency versions only after verifying compatibility and licence. Create a lock file if the chosen tool supports one.
4. Create the package skeleton under `src/localagentbridge/`. Include only what Sprint 0 needs: `__init__.py`, `__main__.py`, `cli/app.py` and `config/settings.py`. Do not create any other module, and do not create empty placeholder modules for later sprints.
5. Implement `lab --help` and `lab --version`. They must not require Ollama or any model.
6. Create the test structure (`tests/unit/`, `tests/integration/`, `tests/security/`, `tests/e2e/`, `tests/windows/`) with tests for package import, CLI help and version, and configuration defaults. The configuration defaults must match ARCHITECTURE §13: loopback endpoints, read-only workspaces, egress `metadata`, Git disabled, web search disabled, no test execution.
7. Add `.gitignore` and `.editorconfig`. Exclude virtual environments, local configuration, logs, databases, staging areas, model weights, temporary patches, build artifacts and secrets.
8. Add `LICENSE` only if the owner has accepted decision D1. Otherwise report that it is pending, and do not create it.
9. Add entries to `THIRD_PARTY_NOTICES.md` only for dependencies you actually add, with licences verified from upstream sources.
10. Add a lightweight CI workflow that runs lint, the format check, the type check and the tests on Windows, with no internet services, model downloads, GPU, Ollama, SearXNG, Docker or Qdrant.
11. Run the documentation consistency check (TESTING §6), or report that it is not yet implemented.
12. Run every available check and report the real output.

## Explicitly forbidden in Sprint 0

- Ollama, llama.cpp or any provider call.
- MCP server or client code.
- SearXNG or any other network client.
- Approval, apply, reject or staging code.
- Git integration.
- Qdrant, browser automation, plugin runner or test runner.
- A shell tool or any process-execution tool.
- Desktop UI.
- Automatic model or binary downloads.
- Broad refactors or speculative abstraction frameworks.

## Acceptance criteria

- The repository installs in a clean Windows 11 Python 3.12 x64 environment.
- `lab --help` and `lab --version` work.
- Tests pass. Report the counts.
- The Ruff lint and format checks pass.
- The type checker passes on the initial code.
- CI is deterministic and needs no GPU, model, network service or Docker.
- No secrets, local absolute paths or machine-specific assumptions are committed.
- The diff contains no unrelated changes.

## Reporting format

1. Files created or changed.
2. Package manager and dependency decisions, with licence and Windows notes.
3. Exact commands executed.
4. Test, lint and type-check results with counts.
5. The CI workflow: what it runs, and whether it has run on a remote runner.
6. Unresolved issues and assumptions, including any pending owner decision.
7. Confirmation that no future-sprint feature was implemented.
8. Recommended next task: Sprint 1, provider foundation.

If a requirement cannot be completed or verified, state that plainly. Do not fabricate a passing result.

---
