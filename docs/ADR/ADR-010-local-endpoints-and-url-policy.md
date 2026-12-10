# ADR-010: Local service endpoints and outbound URL policy

- **Status:** Proposed
- **Date:** 2026-12-10
- **Owner decision:** D7 (non-public search endpoints).

## Context

The documents used `localhost` and `127.0.0.1` inconsistently. The Ollama API includes model-mutating endpoints. The rule for the search endpoint was ambiguous. The non-loopback rule only warned, which conflicts with default deny.

## Decision

1. The default loopback address is `127.0.0.1`, not `localhost`.
2. Non-loopback provider or search endpoints are refused unless they are enabled in configuration. Enabled endpoints are shown by `lab doctor` and logged.
3. The Ollama runtime adapter uses only this allowlist: `GET /api/version`, `GET /api/tags`, `GET /api/ps`, `POST /api/show`, `POST /api/chat`, `POST /api/generate` and `POST /api/embed`. It may not call `POST /api/pull`, `POST /api/push`, `POST /api/create`, `POST /api/copy` or `DELETE /api/delete`.
4. `lab models pull` is a CLI-only command. It asks for confirmation and is not exposed through MCP.
5. Outbound URL rules are those of SECURITY §6. They cover the scheme, credentials, ports, address classes, pinned connections, redirect re-validation, and size and type limits.
6. The search endpoint defaults to loopback or private addresses. A public endpoint requires explicit opt-in, HTTPS and a visible warning. Credentials are never stored in a URL.

## Consequences

Configuration validation enforces points 2 and 6. The Ollama adapter enforces point 3. The fetcher enforces point 5.

## Verification

- `test_runtime_adapter_cannot_pull_create_copy_push_delete`
- `test_non_loopback_endpoint_refused_by_default`
- The SSRF tests in TESTING §4.
