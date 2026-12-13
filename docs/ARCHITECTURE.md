# Architecture: LocalAgentBridge

**Version:** 0.3.0-draft · **Date:** 2026-12-10

Revised after the independent audit. ADR references are listed in `docs/ADR/README.md`.

## 1. Style

A modular monolith. One Python process hosts the application services, provider adapters, the MCP STDIO server, local persistence and, later, the desktop interface. No microservices, message brokers, container orchestration or distributed components in MVP.

Primary rule: domain and application logic do not depend on external frameworks, providers, MCP, the UI, SQLite or the filesystem adapter.

## 2. Trust boundaries and topology

```text
Host agent (Antigravity / Codex)          untrusted input · own permissions · cloud model
   │  MCP over stdio (one child process per host configuration)
   ▼
LAB MCP surface      schema validation · input limits · permission gate · egress policy
   │                 (no approve, apply, reject, shell, test or model-mutation tools)
   ▼
LAB application core    task orchestrator · routing · tool registry · permission policy
   │                    workspace service · search service · staging · audit
   ├──► Provider adapters (loopback by default)
   │       Ollama HTTP API (default) · llama-server HTTP API (optional)
   ├──► Tool adapters: filesystem (read-only) · logs · Git (optional, hardened) · SearXNG · safe URL fetch
   └──► Persistence: SQLite + FTS5 (required) · Qdrant (optional, post-MVP)

Approval channel, separate from MCP
   LAB CLI or desktop ──► approval service ──► apply service (approved patch only)
```

Trust decisions:

- Hosts are external principals with their own permissions. LAB's guarantees cover only operations LAB performs.
- Model output, host messages, project files, web pages, skills and logs are data, never authority.
- The approval channel is reachable only from the local CLI or desktop. It is not reachable through MCP. The residual same-user risk is listed in §16.

The MCP client direction is deferred. MVP provides a server only.

## 3. Package structure (canonical)

This layout supersedes all earlier layouts. Create a module only when its sprint begins. Sprint 0 creates only `__init__.py`, `__main__.py`, `cli/app.py`, `config/settings.py` and the test scaffolding. No empty placeholder modules.

```text
src/localagentbridge/
  __init__.py
  __main__.py
  domain/           entities.py, enums.py, errors.py, policies.py
  application/      orchestrator.py, routing.py, task_service.py, approval_service.py,
                    workspace_service.py, search_service.py, egress_service.py
  ports/            model_provider.py, task_repository.py, tool.py, workspace.py
                    (optional post-MVP: vault.py under ADR-011)
  infrastructure/
    providers/      ollama.py, llamacpp.py
    persistence/    sqlite.py, migrations/
    search/         searxng.py, fetcher.py, extractor.py
    filesystem/     safe_paths.py, file_identity.py, ignore_rules.py
    obsidian/       (optional post-MVP: vault_reader.py, vault_index.py under ADR-011)
    git/            git_cli.py                     (optional; ADR-006)
    monitoring/     resources.py                   (see §14)
    logging/        setup.py, redaction.py
  mcp/              server.py, schemas.py, handlers.py
  tools/            registry.py, permissions.py
    builtin/        system_status.py, workspace_inspect.py, log_analyze.py, web_search.py
  skills/           discovery.py, parser.py, policy.py
  plugins/          manifest.py, policy.py         (no runner in MVP; see §10)
  cli/              app.py, commands/
  desktop/          (Sprint 7; presentation only)
  config/           settings.py
```

Import rules:

- `mcp/`, `cli/` and `desktop/` import `application/`. They never import `infrastructure/` directly.
- `application/` imports `domain/` and `ports/` only.
- `infrastructure/` implements `ports/`.
- Tests enforce these rules (TESTING §2).

## 4. Providers

`ModelProvider` protocol, kept minimal:

- `health() -> ProviderHealth`
- `list_models() -> list[ModelInfo]`, where supported
- `chat(messages, options) -> ChatResult`, with timeout and cancellation
- `capabilities(model_id) -> CapabilityProfile`, from a tested profile and never from the model name
- `close()`

### 4.1 Ollama

- Default provider. Base URL `http://127.0.0.1:11434`.
- Runtime allowlist (ADR-010): `GET /api/version`, `GET /api/tags`, `GET /api/ps`, `POST /api/show`, `POST /api/chat`, `POST /api/generate`, `POST /api/embed`.
- The runtime adapter may not call `POST /api/pull`, `POST /api/push`, `POST /api/create`, `POST /api/copy` or `DELETE /api/delete`. The CLI command `lab models pull` may call `/api/pull` after explicit confirmation. No MCP tool may.
- Do not assume tool-calling or structured-output support.
- Bounded timeouts. Structured errors. No model loading beyond what a requested task needs.

### 4.2 llama.cpp

- Optional. Targets a separately installed and started `llama-server`.
- The endpoint is configured explicitly. The default is loopback. No port is implied.
- Endpoints and version are verified in integration tests before support is claimed.
- LAB does not compile, install or launch native binaries in MVP.
- Ollama and llama.cpp are alternative providers. Do not load two large models at once by default on the 8 GB VRAM reference PC.
- Importing a GGUF into Ollama is an external preparation step. LAB does not generate Modelfiles from workspace content.

## 5. Routing

Deterministic policy first. An optional local classifier may suggest a category, but it cannot override a gate.

### 5.1 Categories and decision schema (ADR-001)

```text
TaskCategory: LOCAL_READ_ONLY | LOCAL_PROPOSE_CHANGE | HOST_AGENT_RECOMMENDED | REJECTED

RoutingDecision:
  category: TaskCategory
  reason_codes: list[str]           # stable identifiers
  gate_results: list[GateResult]    # pass or fail per gate, in order
  selected_provider: str | None
  selected_model: str | None
  context_budget_tokens: int
  risk_class: LOW | MEDIUM | HIGH
```

There is no `destination` field. `category` is the only routing outcome.

### 5.2 Gates (code-enforced, in order)

1. Request validation (size, schema).
2. Workspace registration and permission. The path rules of ADR-007 apply to every path involved.
3. Sensitive-data policy: exclusions and egress mode.
4. Risk classification of the requested operation.
5. Model availability and capability profile.
6. Context budget.
7. Resource status. `unknown` counts as insufficient (§14).
8. Optional classifier suggestion. Gates 1 to 7 run again afterwards.

A failed gate closes the decision: the result is `HOST_AGENT_RECOMMENDED` or `REJECTED`, with reason codes.

### 5.3 Explainability

Each decision persists its reason codes and gate results. The CLI and `lab_get_task_status` show them. MVP routing signals are: category hint (advisory), risk class, workspace policy, model availability, context budget and resource status. Historical model performance is not a routing input in MVP. Benchmark data is post-MVP.

## 6. Tool registry and permissions

Each tool declares a stable name and version; typed input and output schemas; a risk level; required permissions; workspace scope; a timeout; input and output limits; audit metadata; and its egress classification.

### 6.1 Permission vocabulary

| Permission | Meaning | Granted to MCP tools |
|---|---|---|
| `workspace.read` | Bounded reads inside a registered root | Yes, subject to egress |
| `workspace.propose_change` | Writes to the staging area only | Yes, through `lab_delegate_task` |
| `workspace.apply_approved_change` | Applies an approved patch | No. CLI and desktop only |
| `logs.read` | Reads registered log paths | Yes, subject to egress |
| `git.read` | Hardened, read-only Git (ADR-006) | Only if Git is enabled |
| `web.search` | SearXNG query | Yes, only when configured |
| `web.fetch_public` | Fetch of a public page (ADR-010) | Yes, subject to egress |
| `model.infer` | Local inference | Yes |
| `system.status` | Health and resource summary | Yes |
| `approval.write` | Approve or reject | Never |
| `process.run` | Any process | Not in MVP |
| `model.mutate` | Pull, create, copy, push or delete models | Never through MCP; `pull` is CLI only |
| `config.write` | Change configuration | Never through MCP |

Grants come only from the central policy. Skill sidecars and tool schemas are requests.

### 6.2 Tool output

Tool output is untrusted data with provenance: tool name, time, source path or URL, and egress mode. It is never returned to a host as an instruction.

## 7. MCP server

- Official MCP Python SDK. A major-version range is pinned at Sprint 2. The latest version verified on PyPI at this revision is 2.3.0.
- STDIO transport only. No HTTP listener.
- stdout carries protocol messages only. Logs go to stderr or rotating files.
- Schemas are small and explicit. Unknown fields are rejected.
- The tool list is canonical in `docs/PRD.md` §8 and `docs/ADR/ADR-002-mcp-contract.md`.
- Tests cover startup, listing, valid and invalid calls, oversized input, cancellation, errors and the absence of forbidden tools.

Host configuration instructions are in `docs/DEVELOPMENT.md` §6 and are rechecked against installed host versions before each release.

## 8. Search and URL subsystem (ADR-010)

- SearXNG is an optional external service. LAB does not bundle or modify it.
- The user configures the endpoint. The default is a loopback or private address. A public endpoint needs explicit opt-in and HTTPS.
- SearXNG must have JSON output enabled. Apply timeouts, query length limits, result count limits and rate limits.
- Return title, URL, snippet and engine metadata. Snippets are labelled as snippets.
- Fetch page content only when needed, under the URL policy in SECURITY §6. Strip scripts. Do not execute JavaScript.
- Keep the source URL, fetch time, status and extraction method.
- All web content is untrusted prompt-injection material.
- Never claim to have read a page when only a snippet was received.
- No link-graph crawling in MVP.

## 9. Skills

Portable Agent Skills directory convention:

```text
skill-name/
  SKILL.md          required frontmatter and instructions
  scripts/          optional; never executed automatically
  references/       optional
  assets/           optional
  labbridge.toml    optional LAB extension; requests only
```

- Skill instructions never grant permissions. The central permission policy is authoritative.
- Scripts are inert in MVP.
- Discovery reads names and descriptions first. The full `SKILL.md` loads only when selected. Per-skill size limits apply.
- `labbridge.toml` is a LAB extension and is not part of the vendor-neutral specification.

## 10. Plugins and process boundary

- MVP loads no third-party Python package or executable into the main process. MVP validates plugin manifests only.
- No plugin runner exists in MVP. `plugins/runner.py` is created only after a dedicated security ADR is Accepted.
- A virtual environment, a subprocess or a working directory is not a security sandbox. Any future runner needs OS-level containment, network disabled by default, a scrubbed environment, process-tree termination and Windows validation.
- The same rules apply to any future test runner (ADR-003).

## 11. Persistence and data locations

- SQLite stores settings, workspaces, tasks, tool-call metadata, approvals, the staging index and optional benchmark records. Migrations and transactions are used from the first schema.
- FTS5 indexes only explicitly selected, non-sensitive text.
- Data locations (SECURITY §10):
  - Non-secret configuration: `%APPDATA%\LocalAgentBridge\`.
  - Database, staging and logs: `%LOCALAPPDATA%\LocalAgentBridge\`. This folder is not roaming, so task content and staged diffs are not synced to other machines.
  - Secrets, if ever needed: Windows Credential Manager. Never in config files or URLs.
- Staging artifacts expire and are removed (SECURITY §10).
- Qdrant (post-MVP) sits behind a `VectorStore` interface and a feature flag. LAB works without it.
- Repositories are not ingested whole. Only bounded, explicitly scoped files that pass the exclusion rules are indexed.

## 12. UI

- The CLI is first and operationally complete.
- The desktop is a PySide6 thin client (Sprint 7) that calls the same services as the CLI.
- UI widgets make no model calls, no direct database writes and no security decisions.
- PySide6 licensing is verified before packaging (ADR-008).

## 13. Configuration

- Typed settings object, validated at load time.
- Safe defaults: loopback endpoints; no automatic model or binary downloads; no plugin execution; read-only workspaces; egress `metadata`; Git disabled; web search disabled until configured; no test execution.
- Configuration covers provider endpoints, default model, SearXNG endpoint, registered workspaces, size limits, retention and logging level.
- Config files never contain secrets.

## 14. Monitoring and resource status

- Module: `infrastructure/monitoring/resources.py`.
- Sources: NVIDIA management data where available; system memory through a standard or vetted library; provider-reported timings.
- Values are timestamped. Missing or stale values are reported as `unknown`.
- Routing treats `unknown` as insufficient for local execution (§5.2).
- Monitoring never blocks the request path for longer than its timeout.
- The exact measurement method is chosen in Sprint 2 and recorded in an ADR amendment. **Open.**

## 15. Logging and redaction

- Logs contain: tool name, task ID, timing, status, egress mode, response size, error class and bounded diagnostics.
- Logs never contain secrets, credentials, full source files, prompt payloads by default, or unredacted host messages.
- A redaction filter is part of the logging setup and has unit tests.
- Clear-history and retention controls exist in the CLI.

## 16. Known residual risks

| Risk | Why it remains | Mitigation |
|---|---|---|
| A host agent acts with its own permissions | LAB cannot constrain external hosts | Documented. Host settings are verified per host (DEVELOPMENT §6). Host write access is restricted where the host allows it. |
| A same-user process drives the approval CLI | A local CLI cannot authenticate a person beyond the OS account | Hash-bound approval, interactive confirmation, no MCP path, expiry, single use, audit records |
| Permitted summaries or excerpts reach cloud models | That is the purpose of hosts | Default `metadata`; per-workspace opt-in; redaction; size audit |
| Windows filesystem edge cases | Many path behaviours exist | ADR-007 rules; Windows tests; file identity checks |
| Dependency and supply-chain risk | Third-party code | Licence checks, pinned ranges, dependency review at release |
| Local model output quality | Models are not authorities | Output is untrusted; approval is required for any change |

## 17. Technology choices

| Area | Choice | Status |
|---|---|---|
| Language | Python 3.12 | Decided |
| Local inference | Ollama (default); llama.cpp `llama-server` (optional) | Decided |
| MCP | Official MCP Python SDK | Decided; version range at Sprint 2 |
| Persistence | SQLite + FTS5 | Decided |
| Desktop | PySide6 | Decided; licence verification pending (ADR-008) |
| Web search | SearXNG (optional, external) | Decided |
| Vector store | Qdrant (optional, post-MVP) | Deferred |
| Git | Optional, hardened (ADR-006) | Proposed (D5) |
