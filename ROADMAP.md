# Roadmap

The roadmap is intentionally small. Each stage must pass its exit criteria before the next stage starts.

## Sprint 0 — Repository foundation

**Build:** Python package skeleton, docs, configuration shape, test/lint/type-check setup, minimal CI, contribution and AI-agent rules.

**Do not build:** model inference, MCP server, web search, desktop GUI, plugin runner, Qdrant.

Exit criteria:
- Clean Windows environment can create the venv and install development dependencies.
- Package imports and CLI entry point returns help/version.
- Ruff, mypy (or chosen type checker), and pytest run.
- CI runs deterministic tests without network/model downloads.
- No hard-coded user-specific paths or secrets.
- PRD/architecture/security/ADRs consistent.

## Sprint 1 — Provider foundation

- Implement provider protocol.
- Implement Ollama health, model list, and text generation.
- Implement optional llama.cpp server adapter.
- Add timeout, cancellation, structured errors, model capability profiles.
- Add mocked tests and opt-in local integration tests.

Exit: both providers can be configured and diagnosed; Ollama is default; missing llama-server is a clean degraded state.

## Sprint 2 — Core tools and task routing

- Implement task entity/status and repository.
- Implement deterministic router.
- Implement tool registry and permission policy.
- Implement read-only workspace registration, listing, bounded reads, and log analysis.

Exit: routing decisions are explainable; traversal/secret tests pass.

## Sprint 3 — MCP STDIO server

- Implement small MCP tool surface.
- Add host configuration instructions for Antigravity and Codex.
- Test protocol startup, listing, calls, errors, and cancellation.

Exit: both hosts manually discover and call the server with a documented test task. Do not claim compatibility until verified against actual installed versions.

## Sprint 4 — Search and skills

- Implement SearXNG JSON search client (optional endpoint).
- Implement safe fetch/extraction with SSRF protections.
- Implement Agent Skills discovery and LAB sidecar parser.
- Keep skill scripts inert.

Exit: web search is disabled cleanly when unconfigured; fetched content has source metadata; skills cannot grant permissions.

## Sprint 5 — Patch proposal and approval

- Generate a patch in a staging area or isolated Git worktree.
- Display unified diff.
- Bind approval to hashes and explicit file list.
- Apply only after local user approval.

Exit: negative approval/security scenarios pass; no MCP/LLM path can approve.

## Sprint 6 — CLI and persistence hardening

- Complete CLI commands.
- SQLite migrations, task history, FTS5.
- Diagnostics, logs, backup/export.

Exit: MVP workflows can be operated from CLI.

## Sprint 7 — Minimal desktop

- PySide6 status page, task history, diff/approval view.
- Reuse application services.
- Keep settings small.

Exit: CLI and GUI behavior is consistent; packaging/licensing notices present.

## Post-MVP

- Optional Qdrant local semantic search with local embeddings.
- MCP client and explicitly allowlisted external MCP servers.
- Isolated third-party plugin runner only after a dedicated security ADR and Windows validation.
- More providers, benchmark dashboard, browser automation, multi-device inference only when justified.

## Release gates

A release cannot claim a feature is supported unless it is implemented, tested, documented, and verified on Windows. Model performance tables must be measured on actual hardware and must state model quantization, context, provider, GPU offload, and temperature/settings.
