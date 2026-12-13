# Roadmap: LocalAgentBridge

**Version:** 0.3.0-draft · **Date:** 2026-12-10

This is the only authoritative sprint sequence. Sequences in archived documents have no authority.

Each sprint must pass its exit criteria before the next one starts. A feature counts as done only when its status label in `README.md` is Tested or Verified.

## Sprint 0: Repository foundation

**Build:** the Python package skeleton (ARCHITECTURE §3), `pyproject.toml`, the configuration shape, test, lint and type-check setup, a minimal CI workflow, `.gitignore`, `.editorconfig`, `THIRD_PARTY_NOTICES.md`, contribution and agent rules, and the ADR index with every Proposed ADR listed. `LICENSE` is added only after owner decision D1.

**Do not build:** model inference, MCP server, web search, desktop UI, plugin runner, test runner, shell tool, Qdrant, approval or apply code.

**Exit criteria**

- A clean Windows 11 environment creates the venv and installs the development dependencies.
- `lab --help` and `lab --version` work without Ollama or any model.
- Ruff (lint and format), the chosen type checker and pytest run and pass on the initial code.
- CI runs deterministic tests without network access, model downloads, GPU, Ollama, SearXNG, Docker or Qdrant.
- No hard-coded user-specific paths or secrets. `.gitignore` excludes virtual environments, local configuration, logs, databases, model weights, staging, build artifacts and secrets.
- `docs/` contains every document that AGENTS.md references. No broken links and no references to ADR numbers that do not exist.
- The documentation consistency check passes (TESTING §6).

## Sprint 1: Provider foundation

- Provider protocol (ARCHITECTURE §4).
- Ollama adapter: health, model list, text generation, timeouts, cancellation, structured errors and the runtime endpoint allowlist (ADR-010).
- Optional llama.cpp server adapter with explicit endpoint configuration.
- Capability profiles from tests, never from model names.
- Mocked tests in CI, and opt-in local integration tests.

**Exit:** both providers can be configured and diagnosed; Ollama is the default; a missing `llama-server` is a clean degraded state; the allowlist test passes.

## Sprint 2: Read-only workspace core and routing

- Workspace registration through the CLI only.
- Path policy (ADR-007) with the full Windows test vector set.
- Exclusions, size and recursion limits, bounded reads, workspace inventory and log analysis.
- Task entity, status and repository.
- Deterministic router with gates and reason codes (ADR-001).
- Tool registry with the permission vocabulary (ARCHITECTURE §6.1).
- Pin the MCP SDK major-version range.
- Resource monitoring that reports `unknown` when data is missing (ARCHITECTURE §14).

**Exit:** routing decisions are explainable and deterministic. Traversal, link, hard-link, reserved-name and secret tests pass on Windows.

## Sprint 3: MCP STDIO server

- The nine tools in PRD §8, with canonical names and schemas (ADR-002).
- The egress policy applied to every host-facing response (ADR-005).
- Host configuration instructions for Antigravity and Codex, verified against the installed host versions.
- Tests for startup, listing, valid and invalid calls, oversized input, cancellation, errors and the absence of forbidden tools.

**Exit:** both hosts discover and call the server with a documented test task. No compatibility claim is made until it is verified against the installed versions.

## Sprint 4: Search, fetch and skills

- SearXNG JSON client for the optional endpoint (ADR-010).
- Safe fetch and extraction under the full SSRF control set (SECURITY §6), including redirect and DNS rebinding tests.
- Agent Skills discovery and the LAB sidecar parser. Skill scripts stay inert.

**Exit:** search is cleanly disabled when not configured; fetched content carries source metadata; skills cannot grant permissions; SSRF tests pass.

## Sprint 5: Patch proposal and approval

- Proposal generation in a staging area. Git is not required.
- Risk classes R0 to R3 (SECURITY §4.1).
- Unified diff display from LAB's own generator.
- Approval record and procedure (ADR-004), including expiry, single use and interactive confirmation.
- Apply procedure with preimage checks, atomic per-file writes and backups.

**Exit:** negative approval and security scenarios pass (expired, consumed, replayed, hash mismatch, preimage change, R2 and R3 files). No MCP or model path can approve.

## Sprint 6: CLI and persistence hardening

- Complete CLI commands (PRD §10, criterion 11).
- SQLite migrations, task history and FTS5.
- Diagnostics, logs with redaction, retention, clear-history, and backup and export with exclusions applied.

**Exit:** the MVP workflows can be operated from the CLI alone.

## Sprint 7: Minimal desktop

- PySide6 status, task history, diff and approval views, using the same services as the CLI.
- Packaging and licence notices, after ADR-008 is Accepted.

**Exit:** CLI and desktop behaviour is consistent; licence notices are present and verified.

## Sprint 8: Release preparation

- Full regression tests on Windows 11 x64. Windows 10 ESU validation only if D2 keeps Windows 10 in scope.
- Clean-install test from the documented steps.
- Documentation audit, including ADR status and README labels.
- Dependency licence and vulnerability review.
- Packaging, release notes and the GitHub release.

**Exit:** a reproducible installation and a verified release build.

## Post-MVP (no commitments)

- Qdrant local semantic retrieval with a local embedding model (an ADR is required first).
- MCP client for explicitly allowlisted servers.
- Test runner, under the conditions of ADR-003.
- Plugin runner, after a dedicated security ADR and Windows validation.
- Additional providers, a benchmark dashboard, browser automation, and multi-device inference, only when justified.
- EminBrain integration under ADR-009.
- Obsidian Vault read-only adapter under ADR-011 (requires Sprint 2+ path/egress foundations and Accepted ADR-011).

## Release gates

- A release may claim a feature only when it is implemented, tested, documented and verified on Windows 11 x64.
- Performance tables are measured on the reference hardware. They state the model, quantization, context size, provider, GPU offload and sampling settings.
- Release claims use the status labels defined in `README.md`.
