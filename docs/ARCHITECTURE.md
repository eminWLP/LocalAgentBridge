# Architecture — LocalAgentBridge

## 1. Architectural style

Use a **modular monolith**. One Python application process hosts application services, provider adapters, the MCP STDIO server, local persistence, and (later) the desktop interface. Do not introduce microservices, message brokers, Kubernetes, or distributed orchestration in the MVP.

Primary rule: domain and application logic must not depend on external frameworks.

## 2. Runtime topology

```text
Antigravity / Codex (MCP hosts)
          |
          | stdio (one local child process per host configuration)
          v
+-----------------------------------+
| LocalAgentBridge MCP Server       |
|  - tool schemas                   |
|  - input validation               |
|  - permission gates                |
+-----------------+-----------------+
                  |
                  v
+-----------------------------------+
| Application Core                  |
|  Task Orchestrator                 |
|  Routing Policy                    |
|  Tool Registry + Permission Policy |
|  Approval Manager                  |
|  Workspace Service                 |
|  Search Service                    |
+-------+---------------+-----------+
        |               |
        v               v
 Model Provider     Local Tool Adapters
 Interface          - Filesystem (read-only)
   |                - Git (read-only first)
   |                - Logs
   |                - SearXNG (optional)
   |                - Safe URL fetch
   |
   +--> Ollama HTTP API (default)
   |
   +--> llama-server HTTP API (optional)
        
Persistence: SQLite + FTS5 (required); Qdrant local (optional, post-MVP)
UI: CLI first; minimal PySide6 desktop later, using same services
```

The MCP client direction is intentionally deferred. The MVP provides a server for Antigravity/Codex. Internal tools are registered through LAB's own Tool Registry. A separate MCP client can be added after the core safety model is proven.

## 3. Proposed package structure

```text
src/localagentbridge/
  __init__.py
  __main__.py
  domain/
    entities.py
    enums.py
    errors.py
    policies.py
  application/
    orchestrator.py
    routing.py
    task_service.py
    approval_service.py
    workspace_service.py
    search_service.py
  ports/
    model_provider.py
    task_repository.py
    tool.py
    workspace.py
  infrastructure/
    providers/
      ollama.py
      llamacpp.py
    persistence/
      sqlite.py
      migrations/
    search/
      searxng.py
      fetcher.py
      extractor.py
    filesystem/
      safe_paths.py
      ignore_rules.py
    git/
      git_cli.py
    logging/
      setup.py
  mcp/
    server.py
    schemas.py
    handlers.py
  tools/
    registry.py
    permissions.py
    builtin/
      system_status.py
      workspace_inspect.py
      log_analyze.py
      web_search.py
  skills/
    discovery.py
    parser.py
    policy.py
  plugins/
    manifest.py
    policy.py
    runner.py              # disabled/placeholder until sandbox ADR gate passes
  cli/
    app.py
    commands/
  desktop/                  # minimal UI later; no core logic
  config/
    settings.py
```

Do not create all modules in Sprint 0 as empty files. Sprint 0 creates only the minimum package skeleton and configuration/test scaffolding. Modules appear when their sprint begins.

## 4. Provider abstraction

Define a small `ModelProvider` protocol. Required operations should remain minimal:

- `health()`
- `list_models()` (where supported)
- `chat(messages, options)`
- `capabilities(model_id)` or a tested capability profile
- `close()` / lifecycle cleanup if needed

### Ollama adapter

- Default provider.
- Default base URL: `http://127.0.0.1:11434`.
- Use official local HTTP endpoints and bounded timeouts.
- Do not assume every model supports tool calling or JSON schema output.
- Do not auto-pull models.

### llama.cpp adapter

- Optional provider targeting a separately installed `llama-server` process.
- Default endpoint should be configured explicitly; do not assume a port if not set.
- `llama-server` exposes an HTTP server and OpenAI-compatible endpoints in supported builds; verify the exact endpoint/version in integration tests.
- LAB does not compile, install, or launch native binaries automatically in the MVP.
- Keep llama.cpp and Ollama as alternative selected providers. Do not load two large models simultaneously by default on the 8 GB VRAM reference PC.
- A GGUF may also be imported into Ollama using a Modelfile; Ollama does not quantize GGUF during import. Model conversion/quantization is an external preparation step.

## 5. Routing design

Use deterministic policy first. The router returns:

```text
RoutingDecision:
  destination: LOCAL | HOST_RECOMMENDED | REJECT
  category: LOCAL_READ_ONLY | LOCAL_PROPOSE_CHANGE | HOST_AGENT_RECOMMENDED | REJECTED
  reason_codes: list[str]
  selected_provider: optional provider id
  selected_model: optional model id
  context_budget: integer
```

Hard gates (workspace authorization, risk classification, file permission, sensitive data policy) are code-enforced and cannot be overridden by model output.

Optional local classification may suggest a category, but deterministic gates run before and after it. If classification fails or confidence is insufficient, route conservatively to `HOST_RECOMMENDED` or reject.

## 6. Tool registry

Every tool has:

- Stable name and version.
- Typed input/output schema.
- Risk level.
- Required permissions.
- Workspace scope requirements.
- Timeout and input/output limits.
- Audit event metadata.

The LLM can propose a tool call. The application validates and authorizes it before execution. Tool output is untrusted data and is returned with clear provenance.

MVP built-ins: status, model list, read-only workspace inspection, log analysis, SearXNG search, safe page extraction, task result retrieval, and diff retrieval. No generic `run_shell` tool.

## 7. MCP server

- Use the official MCP Python SDK, current stable v2 documentation at project initialization.
- Use STDIO transport for local host integrations.
- Standard output is protocol-only. Send logs to stderr or rotating log files.
- No HTTP listener is required for the MVP.
- Tool schemas must be small and explicit.
- Never provide a patch-approval MCP tool.
- Test server startup, tool listing, valid call, invalid input, cancellation, and error responses.

Host-specific configuration instructions must be maintained separately in docs and rechecked before each release, because host configuration formats can change.

## 8. Search subsystem

SearXNG is an optional external service dependency, not a bundled search engine. It may be run locally by the user (commonly through Docker/Podman) or be supplied as a trusted private endpoint. The user must configure the URL.

- Require JSON output to be enabled on the selected SearXNG instance.
- Apply request timeout, query length limit, result count limit, and rate limiting.
- Return search metadata: title, URL, snippet, engine/category when available.
- Fetch page content only when needed; strip scripts and active content.
- Preserve source URL, fetch timestamp, status, and extraction method.
- Treat all web content as untrusted prompt-injection material.
- Never claim to have read a page when only a search snippet was received.
- Do not crawl arbitrary link graphs in MVP.

## 9. Skills system

Use the portable Agent Skills directory convention:

```text
skill-name/
  SKILL.md                 # required YAML frontmatter + instructions
  scripts/                 # optional; never auto-executed
  references/              # optional
  assets/                  # optional
  labbridge.toml           # optional LAB-specific extension
```

`labbridge.toml` can declare required built-in tool names, requested read/write permissions, and compatible task categories. It is a LAB extension and must not be represented as part of the vendor-neutral Agent Skills specification.

Skill instructions do not grant permissions. Tool Registry permissions are authoritative. Scripts are inert until invoked through an approved tool runner.

Load skills progressively: discover name/description first, then load full `SKILL.md` only when selected. Enforce per-skill size limits.

## 10. Plugin system boundary

MVP supports plugin metadata/manifest validation only. No arbitrary third-party Python package or executable is loaded into the main process.

Post-MVP runner design:

- Separate helper process.
- Dedicated temporary working directory.
- Explicit environment allowlist (do not inherit secrets).
- Strict argument schema; avoid shell strings.
- CPU/time/output limits where the OS allows.
- Workspace allowlist.
- Network disabled by default.
- Kill process tree on timeout/cancel.
- Package hash and version recorded.

A Python venv, process separation, or a working directory is not a hardened security sandbox. Strong isolation may require an OS/container boundary. Optional Docker/Podman is not a required dependency and its license/terms must be reviewed by the user. Third-party execution stays disabled until tested on Windows.

## 11. Persistence and memory

SQLite stores configuration, workspaces, tasks, tool execution metadata, approvals, and model benchmark records. Use migrations and transactions. FTS5 provides keyword search over explicitly indexed, non-sensitive text.

Optional Qdrant local mode may later provide vector retrieval. It requires a local embedding provider and adds memory/CPU usage. Keep it behind a `VectorStore` interface and feature flag. The product must operate normally without it.

Do not ingest a whole repository by default. Index bounded files selected by ignore rules and explicit user scope.

## 12. UI architecture

CLI is first and operationally complete. Desktop uses PySide6 as a thin presentation client. Both call the same application services. Do not perform model calls, direct database writes, or security decisions in UI widgets.

PySide6 Community Edition is available under LGPLv3/GPLv3 terms. Before redistribution, comply with the applicable LGPL obligations and include notices; licensing must be reviewed. See ADR-008.

## 13. Configuration

Use a typed settings object and a user config file under `%APPDATA%/LocalAgentBridge/` (or another documented per-user path). Never store secrets in source control. Configuration should include provider endpoints, default model, SearXNG endpoint, registered workspaces, size limits, and logging level.

Defaults must be safe: loopback endpoints, no auto model downloads, no auto plugin execution, read-only workspace access, and web search disabled until configured.
