# Product Requirements Document — LocalAgentBridge

**Version:** 0.2.0  
**Date:** 2026-12-08  
**Status:** approved architecture baseline; implementation pending  
**Target:** Windows 10/11 x64  
**Primary user:** an individual developer using free Antigravity and Codex plans who wants suitable work handled locally

## 1. Product summary

LocalAgentBridge (LAB) is a local-first task and tool bridge. It connects coding agents to locally hosted language models and a small, permissioned set of tools. The product is intentionally minimal: reliable local inference, MCP delegation, safe project inspection, optional web search, and an approval-based change proposal flow.

LAB is not an agent platform that promises to autonomously solve every software task. It is a bounded helper that performs well-defined tasks and returns structured, inspectable results to the host agent or user.

## 2. Goals

1. Run useful model inference on the user's Windows PC without paid LLM APIs.
2. Offer one local MCP server that Antigravity and Codex can connect to, subject to each host's current MCP support and configuration.
3. Select appropriate local model backends: Ollama by default, llama.cpp server optionally.
4. Route simple and bounded work locally with explainable reasons.
5. Offer safe, read-only project and log analysis.
6. Offer SearXNG-based web search when a self-hosted SearXNG endpoint is configured.
7. Support portable Agent Skills and a LAB-specific permission sidecar.
8. Persist task history and searchable project notes locally.
9. Propose, review, and apply file changes only after explicit user approval.
10. Provide a minimal CLI first and a modest desktop companion later.

## 3. Non-goals

- Bypassing or manipulating Antigravity/Codex quotas.
- Intercepting every action of a host agent; hosts decide whether to call MCP tools.
- Replacing frontier cloud models on complex architecture or high-risk tasks.
- Training or fine-tuning foundation models.
- Running 30B/70B models quickly on the reference PC.
- Multi-PC inference clusters in the MVP.
- A public plugin marketplace in the MVP.
- Browser automation, unattended web agents, or arbitrary computer-use in the MVP.
- General-purpose shell access for local models.
- Cloud sync, telemetry, hosted accounts, subscription services, or paid APIs.

## 4. User and hardware profile

Reference machine:

- Intel Core i5-12400F
- 32 GB DDR5 RAM
- NVIDIA RTX 4060, 8 GB VRAM
- Windows 10/11 x64

Initial model testing should begin with a small quantized 7B–8B model that supports the necessary chat/tool-call behavior. Models are candidates, not hard-coded guarantees. A 14B quantized model may be tested with partial CPU offload, but performance and memory must be measured. Larger models are experimental and outside MVP acceptance criteria.

The application must report actual runtime/model metadata where available. It must not estimate speed or quality from parameter count alone.

## 5. Scope and release boundaries

### MVP

- Windows setup and diagnostics.
- Ollama provider adapter.
- Optional llama.cpp `llama-server` provider adapter using its local HTTP API.
- Provider health checks and model listing where supported.
- One MCP STDIO server exposing a small tool set.
- Deterministic task classification and explainable routing.
- Tool registry with per-tool permissions.
- Read-only workspace registration, file listing, bounded file reading, and log analysis.
- Sensitive-file exclusions and path containment checks.
- Optional SearXNG search connector; disabled when not configured.
- Search result metadata, page fetch/extraction with strict URL safety checks, and source-linked research output.
- Agent Skills standard loader for user-installed local skill directories.
- LAB sidecar metadata for declaring required tools and requested permissions.
- SQLite task history and FTS5 keyword search.
- Proposed change artifact generation and diff display; application requires local explicit approval.
- CLI for setup, diagnostics, models, workspaces, tasks, and approvals.
- Automated unit and integration tests using mocks; opt-in local integration tests.

### MVP desktop boundary

The product direction includes both CLI and desktop. To keep scope minimal, CLI is the operationally complete interface first. The initial desktop release is a thin PySide6 front end for status, task history, and approval review. It must call the same application services as the CLI; no business logic may live only in the UI. Advanced dashboards and plugin management UI are deferred.

### Post-MVP

- Optional Qdrant local semantic retrieval using a local embedding model.
- MCP client for connecting to explicitly allowlisted third-party/local MCP servers.
- Plugin execution via isolated helper processes after security design review.
- Advanced desktop diagnostics and performance charts.
- Additional provider adapters only after a concrete user need and test plan.
- Browser automation and crawlers only after safe browsing/SSRF controls are proven.

## 6. Functional requirements

### FR-01 — Provider management

The user can configure a local provider endpoint. Ollama is the default provider. llama.cpp is an optional backend requiring a separately installed and started `llama-server`. LAB must not download models or binaries without user consent.

### FR-02 — Model capability profile

Each model profile stores provider, model identifier, tested capabilities, context setting, and notes. Tool calling and structured output are marked supported only after a smoke test or trusted metadata confirmation. Do not infer universal tool-call compatibility from the model family name.

### FR-03 — Task delegation

`lab_delegate_task` accepts a bounded task description, registered workspace ID, requested output, and optional task category. Input sizes and file context are capped. It returns a task ID and structured status.

### FR-04 — Automatic routing

Routing is automatic inside LAB but explainable and conservative. A deterministic rules layer checks task class, risk, workspace scope, model availability, context budget, and resource availability. An optional local classifier may suggest a category, but cannot override security policy. Ambiguous or high-risk tasks are declined or recommended for the host agent.

### FR-05 — Read-only workspace tools

Initial tools provide workspace metadata, bounded file listing, selected file reading, and log analysis. All paths must resolve inside registered workspace roots. Ignore rules and secret exclusions apply before content is provided to a model.

### FR-06 — Web research

When SearXNG is configured, `lab_search_web` queries the configured endpoint. The endpoint must support JSON output. Results include title, URL, engine/source metadata, and snippet where available. A separate safe fetcher may extract page text. The report must distinguish search-result snippets from fetched page content and preserve source URLs. No paid search API is required.

### FR-07 — Skills

Skills use the portable Agent Skills folder convention with `SKILL.md` YAML frontmatter. LAB may read an optional sidecar file such as `labbridge.toml` to declare LAB-specific metadata (required tools, read/write needs, supported task types). This sidecar is a LAB extension, not part of the Agent Skills standard. A skill is instruction content, not a capability grant. Tool permissions are enforced separately.

### FR-08 — Memory

SQLite is the required baseline for task history, settings, approvals, and FTS5 text search. Qdrant local mode is optional and post-MVP; it requires a local embedding model and separate resource/performance checks. The application must work without Qdrant.

### FR-09 — Proposed changes and approval

A local model may produce a patch in a staging area or isolated worktree. The user reviews changed files and unified diff. Approval is bound to a task ID, workspace ID, exact patch hash, explicit file list, and expiration. If the patch or target file state changes, approval is invalidated. Approval is performed only by the user through LAB's local UI/CLI, never through an LLM/MCP instruction.

### FR-10 — Audit and transparency

Store task status, selected model, routing reason, tool calls, timings, errors, approval records, and resulting patch hashes. Do not store full source contents by default. No telemetry leaves the machine.

## 7. Non-functional requirements

- **Local-first:** no mandatory external LLM API or cloud database.
- **Windows-first:** primary installation and tests target Windows 10/11 x64.
- **Safety:** default read-only; deny by default for tools and plugins.
- **Reliability:** timeout, cancellation, structured errors, bounded inputs/outputs.
- **Maintainability:** modular monolith; no microservices in MVP.
- **Performance:** measure actual results on the reference PC; never promise speed without benchmarks.
- **Privacy:** no telemetry or automatic upload of project data.
- **Accessibility:** CLI usable without desktop; desktop review must make diffs readable.
- **Extensibility:** provider, tool, skill, and storage interfaces with minimal implementation burden.

## 8. Initial MCP tools

Expose only tools that are necessary for the first release:

- `lab_system_status` — local provider and application health.
- `lab_list_models` — available configured models.
- `lab_delegate_task` — submit a bounded task for local processing.
- `lab_get_task_status` — retrieve task state.
- `lab_get_task_result` — retrieve structured output.
- `lab_inspect_workspace` — bounded workspace summary.
- `lab_analyze_logs` — analyze selected log files.
- `lab_search_web` — available only when SearXNG is configured.
- `lab_get_proposed_diff` — inspect a proposed change.

Do not expose `lab_approve_patch` as an MCP tool. Host-agent tool invocation is not user approval.

## 9. Task categories

- `LOCAL_READ_ONLY`: documentation, log analysis, code explanation, bounded code review.
- `LOCAL_PROPOSE_CHANGE`: small isolated patch or test draft; changes remain staged until approval.
- `HOST_AGENT_RECOMMENDED`: architecture-wide change, difficult debugging, security-sensitive decisions, large multi-file refactor, or insufficient local capability.
- `REJECTED`: out-of-scope, unauthorized, unsafe, or oversized request.

## 10. Acceptance criteria

MVP is accepted only when:

1. A clean Windows installation can create the Python environment and run diagnostics.
2. Ollama health/model checks work against a local instance.
3. The llama.cpp adapter can connect to a configured local `llama-server` or clearly report unsupported/unavailable status.
4. MCP STDIO server starts and exposes documented tools.
5. Antigravity and Codex connection instructions are manually verified against current host documentation.
6. Routing decisions are deterministic for security/risk gates and produce reasons.
7. Workspace traversal and secret-file tests pass.
8. SearXNG search returns parsed results when a configured endpoint enables JSON format; disabled/unavailable states are reported honestly.
9. Tasks and metadata persist in SQLite; FTS5 search works.
10. Proposed patch cannot be applied without a matching unexpired user approval.
11. CLI core commands work.
12. Minimal desktop UI uses the same application services and supports viewing status/tasks/diffs/approval actions.
13. Automated tests pass in CI without downloading models or contacting live search engines.
14. Dependency licenses and model licenses are documented.

## 11. Product constraints and honesty requirements

- MCP delegation can reduce hosted-model work only when the host agent chooses to invoke LAB. It does not increase or bypass host quotas.
- SearXNG is self-hosted but sends queries to configured search engines. Results can be rate-limited or unavailable.
- llama.cpp CPU/GPU offload can make larger models load, but it cannot make the reference PC equivalent to a high-memory workstation.
- Qdrant and browser automation are optional additions, not MVP requirements.
- “Free” means no paid model/search API is required. It does not promise unlimited search, zero electricity/internet costs, or that every downloadable model has permissive terms.
