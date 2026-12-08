# Sprint 0 — Master Prompt for Codex / Antigravity

Copy the entire prompt below into the coding agent with the LocalAgentBridge repository open.

---

You are the implementation engineer for LocalAgentBridge. Your assignment is **Sprint 0 only**. Follow the repository `AGENTS.md` and read the current PRD, architecture, security, roadmap, testing, development, and ADR documents before editing.

## Mission

Create a clean, maintainable Python repository foundation for a Windows-first local AI bridge. Do not implement product features beyond a minimal package/CLI skeleton.

## Required work

1. Inspect the repository and Git status. Preserve all user changes.
2. Confirm Python 3.12 x64 target and choose a Windows-compatible package/lock workflow. If you choose `uv`, explain why and verify it works; do not silently make it mandatory if it is unavailable.
3. Create `pyproject.toml` with package metadata, Python constraint, console entry point, development dependency group, Ruff configuration, pytest configuration, and type-checker configuration. Select dependency versions only after verifying compatibility; create a lock file if the chosen tool supports it.
4. Create minimal package structure under `src/localagentbridge/` with a `--help` and `--version` CLI that does not require Ollama or any model to be installed.
5. Create initial test structure and tests for package import, CLI help/version, and configuration defaults.
6. Add `.gitignore` and `.editorconfig`. Exclude virtual environments, local config, logs, databases, model weights, temporary patches, build artifacts, and secrets.
7. Add a lightweight CI workflow that runs lint, type checks, and tests without internet services or model downloads. Do not make CI dependent on CUDA, Ollama, SearXNG, Docker, or Qdrant.
8. Add a minimal contribution/development instruction only if needed; keep all decisions consistent with the supplied docs.
9. Check documentation consistency. Do not rewrite approved product decisions without proposing an ADR.
10. Run all available checks and report their real output.

## Explicitly forbidden in Sprint 0

- No Ollama implementation.
- No llama.cpp implementation.
- No MCP server/client implementation.
- No SearXNG connector.
- No Qdrant integration.
- No browser automation.
- No plugin execution or sandbox runner.
- No patch application or shell tool.
- No desktop UI.
- No automatic model downloads.
- No broad refactor or speculative abstraction framework.

## Acceptance criteria

- The repository installs in a clean Windows Python 3.12 environment.
- `lab --help` works.
- `lab --version` works.
- Basic tests pass.
- Ruff check and format check pass.
- Type checker passes on the initial code.
- CI is deterministic and does not need a GPU, model, or network service.
- No secrets, local absolute paths, or machine-specific assumptions are committed.
- `git diff` is reviewed and no unrelated files are changed.

## Reporting format

At completion, report:

1. Summary of files created/changed.
2. Package manager and dependency decisions, including license/Windows notes.
3. Exact commands executed.
4. Test/lint/type-check results with counts.
5. CI workflow behavior.
6. Any unresolved issues or assumptions.
7. Confirmation that no future-sprint features were implemented.
8. Recommended next task: Sprint 1 provider foundation.

If a requirement cannot be completed or verified, state that plainly. Do not fabricate a passing result.

---
