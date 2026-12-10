# Testing Strategy

## Sprint 0

- Package import and version metadata
- CLI help and version output
- Safe configuration defaults
- Ruff lint and format checks
- Mypy strict type checking
- CI on Windows with Python 3.12 and no model/service downloads

## Later sprints

- Provider adapters: mocked HTTP tests plus opt-in local integration tests
- Workspace access: path traversal, symlink/junction escape, sensitive-file exclusions, size limits, and race-condition tests
- Routing and permissions: deterministic policy tests, deny-by-default cases, and explainable reason codes
- MCP: STDIO startup, tool listing, valid/invalid calls, cancellation, bounded payloads, and clean stdout
- Web: SSRF, redirect, DNS rebinding, private-IP, timeout, response-size, and prompt-injection tests
- Patch approval: hash mismatch, expired/replayed approval, modified preimage, and exact-path enforcement
- Persistence: migrations, transaction rollback, backup and restore

Tests must not require CUDA, Ollama, SearXNG, Docker, live web services, or downloaded models in CI.
