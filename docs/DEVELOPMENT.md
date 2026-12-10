# Development Guide: LocalAgentBridge

**Version:** 0.3.0-draft · **Date:** 2026-12-10

## 1. Environment

- Windows 11 x64 is the primary platform. Python 3.12 x64.
- Use a virtual environment in the project folder (`.venv`). It is git-ignored.
- The commands below are planned. Sprint 0 must confirm them and update this section.

  ```powershell
  py -3.12 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  python -m pip install --upgrade pip
  python -m pip install -e ".[dev]"
  python -m pytest
  python -m ruff check .
  python -m ruff format --check .
  python -m mypy src
  ```

- The package manager and lock file are chosen in Sprint 0. If a tool other than pip is chosen, record the reason in a new ADR and verify that it works on Windows. Do not make it mandatory silently.

## 2. Dependency policy

- Prefer the Python standard library.
- Add a dependency only with a stated reason, a licence check and a maintenance check.
- Pin or constrain versions. Record each verified licence in `THIRD_PARTY_NOTICES.md`.
- No dependency may run code at import time for convenience, and no dependency may download models.
- Run a dependency vulnerability review before each release.

## 3. Local data locations

- Configuration (non-secret): `%APPDATA%\LocalAgentBridge\`.
- Database, staging and logs: `%LOCALAPPDATA%\LocalAgentBridge\` (non-roaming).
- Test fixtures live under `tests/`. They never contain real secrets or personal data.

## 4. Secrets and personal data

- No secrets in source code, configuration files, fixtures, logs, URLs or commit messages.
- Do not commit local absolute paths or machine-specific values.
- Use the GitHub no-reply address for commit author e-mail in future commits. Existing history is not rewritten unless the owner decides to.

## 5. Git workflow

- Work on a feature branch. Do not commit to `main` without explicit permission.
- Run `git status` before any significant operation.
- Never force-push. Never rewrite published history without explicit permission.
- Commit messages describe the change and the sprint it belongs to.

## 6. Host agent configuration (Antigravity and Codex)

- Host configuration formats change. Before each release, check the current documentation for each host and record the version that was tested.
- Configure LAB as a STDIO server that points to the installed `lab` entry point.
- Where a host allows it, disable or restrict its own file-write and command permissions for the registered workspace. Record the exact setting used. Do not claim that LAB restricts the host.
- Verify that the tool list shown by the host matches PRD §8.

## 7. Release procedure

1. The documentation consistency check passes (TESTING §6).
2. Every ADR that the release relies on is Accepted. Proposed ADRs that the release relies on are accepted or removed from scope.
3. README status labels match executed test results.
4. The licence files and `THIRD_PARTY_NOTICES.md` are current.
5. A clean Windows 11 installation passes from the documented steps.
6. A Windows 10 check is performed only if D2 keeps Windows 10 in scope.
7. Release notes list only Tested or Verified claims.

## 8. Logging during development

- Use the logging setup (stderr or rotating files). The MCP server never writes to stdout except protocol messages.
- INFO for lifecycle events, WARNING for degraded states, ERROR for failures. No content at any level.
