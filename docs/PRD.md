# Product Requirements Document: LocalAgentBridge (LAB)

**Version:** 0.3.0-draft
**Date:** 2026-12-10
**Status:** Revised after an independent documentation audit (see `docs/CHANGELOG.md`). Items marked **[OWNER DECISION]** are proposals that need owner approval. Proposed ADRs (see `docs/ADR/README.md`) must be accepted before the features they cover are implemented.
**Target:** Windows 11 x64 (primary). Windows 10 x64 only while covered by Microsoft consumer ESU (§4).
**Primary user:** an individual developer who uses free or low-cost Antigravity and Codex plans and wants suitable work handled locally.

## 1. Product summary

LocalAgentBridge (LAB) is a local-first task and tool bridge. It lets host coding agents delegate bounded work to locally hosted language models, and it offers a small set of permissioned, mostly read-only tools. File changes are only proposed, staged and applied after explicit local approval.

LAB is a bounded helper. It performs well-defined tasks and returns structured, inspectable results. It does not solve software tasks autonomously, and it does not control the host agent's own actions.

## 2. Goals

1. Run useful local inference on the user's Windows PC without a paid LLM API.
2. Offer one local MCP STDIO server that Antigravity and Codex can connect to, subject to each host's current MCP support.
3. Support Ollama (default) and, optionally, llama.cpp `llama-server`.
4. Route simple, bounded work locally with explainable reasons. Route everything else to the host.
5. Offer read-only project and log analysis.
6. Offer web search through a self-hosted SearXNG endpoint when one is configured.
7. Support portable Agent Skills and a LAB permission sidecar. Skills never grant permissions.
8. Persist task history and searchable notes locally.
9. Propose, review and apply file changes only after explicit local approval.
10. Provide a CLI first and a minimal desktop companion later.
11. Minimize the data that leaves the machine through host responses.

## 3. Non-goals

- Bypassing or manipulating Antigravity or Codex quotas or internal systems.
- Intercepting every action of a host agent. Hosts decide whether to call LAB tools.
- Replacing frontier cloud models for complex architecture or high-risk work.
- Training or fine-tuning models.
- Running 30B or 70B models quickly on the reference PC.
- Multi-PC inference clusters.
- A public plugin marketplace.
- Browser automation, unattended web agents or computer use.
- A generic shell, for local models or hosts.
- Running project code (tests, build scripts) in MVP.
- Approval through MCP or through any model-driven path.
- Sending private file contents to external services by default.
- Cloud sync, telemetry, hosted accounts, subscriptions or paid APIs.

## 4. Users, hardware and platform

**Reference machine:** Intel Core i5-12400F, 32 GB DDR5 RAM, NVIDIA RTX 4060 with 8 GB VRAM.

**Operating system**
- Windows 11 x64 is the primary target and the basis for release claims.
- Windows 10 x64 is supported only on devices enrolled in Microsoft's consumer Extended Security Updates (ESU). As of 2026-12-10, Microsoft's stated end date for consumer ESU is October 12, 2027. Enrollment conditions vary by region. In the European Economic Area the free option requires a Microsoft account. Verify the status before each release. **[OWNER DECISION D2]**

**Host plans**
- Codex is included in ChatGPT plans, including Free and Go, with usage limits that vary by plan. Codex Cloud is not included in Free or Go.
- Antigravity has a free Individual tier with weekly rate limits. The vendor has reduced free-tier limits over time.
- "Free" in this document means that no paid model or search API is required. It does not mean unlimited host usage. LAB does not promise any host quota or savings.

**Models.** The application reports the runtime and model metadata that a provider exposes. It does not estimate speed or quality from parameter count. A 14B quantized model may be tested with partial CPU offload. Larger models are experimental and outside MVP acceptance.

## 5. Scope and release boundaries

### MVP
- Windows setup and diagnostics (`lab doctor`).
- Ollama provider adapter with a runtime endpoint allowlist (ADR-010).
- Optional llama.cpp `llama-server` adapter, from Sprint 1.
- Provider health checks and model listing where supported.
- One MCP STDIO server exposing the tools in §8.
- Deterministic classification and explainable routing (ADR-001).
- Tool registry with per-tool permissions (ARCHITECTURE §6).
- Read-only workspace registration (CLI only), file listing, bounded reads and log analysis.
- Sensitive-file exclusions and Windows-aware path containment (ADR-007).
- Egress policy for every host-facing response (ADR-005).
- Optional SearXNG search, disabled when not configured (ADR-010).
- Page fetch and extraction under strict URL safety rules (ADR-010).
- Agent Skills loader for user-installed skill directories, and the LAB sidecar.
- SQLite task history and FTS5 keyword search.
- Proposed changes generated in a staging area, a unified diff, and application only after a matching, unexpired local approval (ADR-004).
- CLI for setup, diagnostics, models, workspaces, tasks and approvals.
- Minimal PySide6 desktop for status, task history, diffs and approval review, using the same services as the CLI (Sprint 7).
- Automated unit, integration (mocked) and security tests, and opt-in local integration tests.

### Post-MVP
- Optional local semantic retrieval with Qdrant and a local embedding model.
- MCP client for explicitly allowlisted servers.
- A test runner, only under ADR-003 conditions.
- Plugin execution in isolated helper processes, after a dedicated security ADR.
- Additional providers, once there is a concrete need and a test plan.
- Browser automation or crawlers, after SSRF controls are proven.
- EminBrain integration under ADR-009.

## 6. Functional requirements

**FR-01 Provider management.** The user configures local provider endpoints. Ollama is the default. llama.cpp requires a separately installed and started `llama-server`. LAB never downloads models or binaries automatically. A model pull is a CLI-only action that needs explicit confirmation.

**FR-02 Capability profile.** Each model profile stores provider, model identifier, tested capabilities, context setting and notes. Tool calling and structured output count as supported only after a smoke test or trusted metadata confirms them.

**FR-03 Task delegation.** `lab_delegate_task` accepts a bounded task description, a registered workspace ID, the requested output and an optional category hint. Input sizes and file context are capped. The hint is advisory; LAB decides the category. The tool returns a task ID, the routing decision and a structured status.

**FR-04 Routing.** Routing is automatic inside LAB, explainable and conservative. Deterministic gates check the category, risk, workspace policy, model availability, context budget and resource status. Unknown resource status counts as insufficient for local execution. An optional local classifier may suggest a category but cannot override any gate. Ambiguous or high-risk tasks are declined or returned as `HOST_AGENT_RECOMMENDED`.

**FR-05 Read-only workspace tools.** Tools provide workspace metadata, bounded file listing, selected file reads and log analysis. Every path resolves inside a registered root (ADR-007). Exclusions apply before content is read. Content returned to a host passes the egress policy (FR-11).

**FR-06 Web research.** When SearXNG is configured, `lab_search_web` queries it. The endpoint must support JSON output. Results include title, URL, engine metadata and snippet where available. A separate fetcher may extract page text under ADR-010. Reports distinguish snippets from fetched content and keep source URLs and fetch times. No paid search API is required.

**FR-07 Skills.** Skills follow the portable Agent Skills folder convention with `SKILL.md` frontmatter. An optional `labbridge.toml` sidecar declares LAB metadata: required tools, requested permissions and task types. Sidecar permissions are requests. A skill is instruction content and never a grant. Skill scripts are never executed automatically.

**FR-08 Memory.** SQLite is required for task history, settings, approvals and FTS5 search. Qdrant is optional and post-MVP. LAB works without it.

**FR-09 Proposed changes and approval.** A local model may produce a patch in a staging area. The user reviews the changed files, their risk classes and the unified diff. Approval binds to the task ID, workspace ID, canonical workspace path, patch SHA-256, the exact file list, the preimage hash of each target file and an expiry time (ADR-004). If the patch or any target file changes, the approval is invalidated. Approval happens only through LAB's CLI or desktop, never through MCP or a model instruction.

**FR-10 Audit.** LAB stores task status, selected model, routing reason, tool-call metadata, timings, errors, approval records and patch hashes. LAB does not store full source contents, except inside staging artifacts that have a retention policy (§7).

**FR-11 Egress.** Every host-facing response declares its egress mode. The default is `metadata`. `summary` and `excerpts` need explicit per-workspace configuration. The audit log records response size and field classes, not content (ADR-005).

**FR-12 Local endpoints.** Ollama and llama-server endpoints default to loopback. A non-loopback endpoint needs explicit opt-in and is shown by `lab doctor` (ADR-010).

**FR-13 Git integration.** Git integration is optional and off by default in MVP. When enabled, Git runs only in the hardened configuration of ADR-006. LAB generates its own unified diffs. **[OWNER DECISION D5]**

**FR-14 EminBrain (post-MVP).** Any integration follows ADR-009. Neither product reads the other's database, files or approval store.

## 7. Non-functional requirements

- **Local-first:** no mandatory external LLM API or cloud database.
- **Windows-first:** installation and tests target Windows 11 x64.
- **Safety:** read-only by default; deny by default for tools and plugins.
- **Privacy:** no telemetry; no automatic upload; the minimum data goes to hosts (FR-11).
- **Reliability:** timeouts, cancellation, structured errors, bounded inputs and outputs.
- **Retention:** staging artifacts expire after 7 days by default (**D9**). Task history and logs are kept for 90 days by default (**D10**). Both are configurable, and clear-history controls exist.
- **Maintainability:** modular monolith; no microservices in MVP.
- **Performance:** measured on the reference PC; no speed promises without benchmarks.
- **Accessibility:** the CLI works without the desktop; diffs are readable in the desktop.
- **Extensibility:** provider, tool, skill and storage interfaces with minimal implementation burden.

## 8. MCP tools (canonical)

Exposed in MVP. The names are canonical (ADR-002).

| Tool | Purpose | Default egress |
|---|---|---|
| `lab_system_status` | Provider health, application version, resource summary | metadata |
| `lab_list_models` | Configured models and capability profiles | metadata |
| `lab_delegate_task` | Submit a bounded task for local processing | metadata |
| `lab_get_task_status` | Task state | metadata |
| `lab_get_task_result` | Structured result | summary |
| `lab_inspect_workspace` | Bounded workspace summary | metadata |
| `lab_analyze_logs` | Analysis of selected log files | summary |
| `lab_search_web` | Search through SearXNG; only when configured | metadata |
| `lab_get_proposed_diff` | Proposal metadata; diff body only with `excerpts` egress | metadata |

Never exposed through MCP, under any configuration: approve, reject, apply, workspace registration, shell or process execution, test execution, model pull/create/copy/push/delete, configuration writes, arbitrary file reads.

## 9. Task categories (canonical)

- `LOCAL_READ_ONLY`: documentation, log analysis, code explanation, bounded review.
- `LOCAL_PROPOSE_CHANGE`: a small, isolated patch or test draft. It stays staged until approved.
- `HOST_AGENT_RECOMMENDED`: architecture-wide change, difficult debugging, security-sensitive decisions, large multi-file refactors, or insufficient local capability.
- `REJECTED`: out of scope, unauthorized, unsafe or oversized.

### 9.1 Initial model candidates

Candidates, not requirements: `qwen3:8b` (general) and `qwen2.5-coder:7b` (code). The user can add, remove or change models. Each candidate is checked for licence before any documentation recommends it (`THIRD_PARTY_NOTICES.md`).

## 10. Acceptance criteria

MVP is accepted only when all of these are demonstrated on Windows 11 x64:

1. A clean installation creates the Python environment and `lab doctor` runs.
2. Ollama health and model checks work against a local instance.
3. The llama.cpp adapter connects to a configured `llama-server`, or reports unavailable status clearly.
4. The MCP STDIO server starts and exposes exactly the tools in §8.
5. Antigravity and Codex connection instructions are verified manually against the installed host versions.
6. Routing decisions are deterministic for security gates and include reasons.
7. Traversal, link, hard-link, reserved-name and secret-file tests pass, including the Windows vectors in ADR-007.
8. SearXNG returns parsed results when its endpoint enables JSON. Disabled or unavailable states are reported honestly.
9. Tasks and metadata persist in SQLite, and FTS5 search works.
10. A proposed patch cannot be applied without a matching, unexpired, unconsumed local approval.
11. CLI core commands work.
12. The minimal desktop uses the same services and supports status, tasks, diffs and approval actions.
13. Automated tests pass in CI without downloading models or contacting live search engines.
14. `LICENSE` and `THIRD_PARTY_NOTICES.md` exist, and dependency licences are verified against upstream sources.
15. Default egress is `metadata`. A test shows that no file content reaches a host response unless the workspace is configured otherwise.
16. Tests confirm that the MCP tool list has no approval, apply, shell, test or model-mutation tools.
17. Tests confirm that the Ollama runtime adapter cannot call pull, create, copy, push or delete.

## 11. Constraints and honesty requirements

- MCP delegation reduces hosted-model work only when the host chooses to call LAB. It does not raise or bypass host quotas.
- Host agents are external and keep their own permissions. LAB cannot constrain them, and the documentation says so.
- SearXNG is self-hosted but sends queries to the configured search engines, which may rate-limit or be unavailable.
- llama.cpp offload can load larger models, but it does not make the reference PC equivalent to a high-memory workstation.
- Anything returned to a host may be processed by that host's cloud model. The egress settings decide what leaves the machine.
- Release claims use the status labels defined in `README.md`.

## 12. Open owner decisions

| ID | Decision | Proposed default |
|---|---|---|
| D1 | Project licence | MIT (candidate `LICENSE` provided) |
| D2 | Windows 10 support statement | Windows 11 primary; Windows 10 only under consumer ESU |
| D3 | Excerpt egress | Available, but off by default per workspace |
| D4 | Approval expiry default | 30 minutes (configurable, 5 to 60) |
| D5 | Git integration in MVP | Optional, off by default |
| D6 | Test execution | Removed from MVP (ADR-003) |
| D7 | Non-public search endpoints | Refused unless explicitly enabled |
| D8 | EminBrain integration timing | Post-MVP (ADR-009) |
| D9 | Staging artifact retention | 7 days |
| D10 | Task history and log retention | 90 days |
