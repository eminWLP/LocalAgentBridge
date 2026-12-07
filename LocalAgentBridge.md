# LocalAgentBridge
## Product Requirements Document (PRD), Technical Design & AI Development Constitution

**Project:** LocalAgentBridge  
**Codename:** LAB  
**Version:** 0.1.0 — Architecture Baseline  
**Status:** APPROVED FOR IMPLEMENTATION  
**Platform:** Windows 10/11  
**Primary language:** Python 3.12+  
**Architecture:** Modular monolith + MCP adapters  
**Local inference:** Ollama  
**Primary integrations:** Google Antigravity, OpenAI Codex  
**Interface:** CLI first, Desktop second  
**License proposal:** MIT

---

# 1. Vision and Mission

LocalAgentBridge is a local-first AI task orchestration system designed to reduce dependence on cloud AI quotas by delegating suitable development tasks to locally hosted language models.

It acts as a shared local workforce for external coding agents.

The system must:

- Connect to local Ollama models.
- Expose task delegation tools through MCP.
- Support Antigravity and Codex.
- Automatically classify and route suitable tasks.
- Generate code changes in isolated workspaces.
- Require explicit user approval before applying proposed modifications.
- Measure model performance and task quality.
- Provide transparent usage and resource statistics.
- Offer both terminal and desktop interfaces.

## 1.1 Core philosophy

LocalAgentBridge must never pretend that a small local model has the same capabilities as a premium cloud model.

Its responsibility is to identify tasks that can be handled reliably by local models, execute them efficiently, and return verifiable results.

The system should optimize for:

1. Reliability.
2. Security.
3. Local execution.
4. Low resource consumption.
5. Token and quota savings.
6. Extensibility.

---

# 2. Target Hardware

Initial development and performance testing must use the following reference machine:

| Component | Specification |
|---|---|
| CPU | Intel Core i5-12400F |
| RAM | 32 GB DDR5 |
| GPU | NVIDIA RTX 4060 |
| VRAM | 8 GB |
| Operating system | Windows |
| Inference engine | Ollama |

## 2.1 Hardware constraints

The application must not assume that large models fit entirely into VRAM.

Initial model profiles:

- Qwen3 8B: general-purpose local assistant.
- Qwen2.5-Coder 7B: code-focused tasks.
- Additional models: dynamically discovered through Ollama.

Initial context target: 4K–8K tokens, configurable per model.

The application must monitor:

- GPU and RAM utilization when available.
- Model loading time.
- Inference duration.
- Context configuration.
- Token generation speed when exposed by the provider.
- Model availability and errors.

No model should be downloaded automatically without user permission.

---

# 3. Product Scope

## 3.1 MVP — Mandatory

The first functional release must include:

1. Ollama connection management.
2. Model discovery.
3. Model health checks.
4. MCP server using STDIO transport.
5. Antigravity integration.
6. Codex MCP integration.
7. Automatic task classification.
8. Local task execution.
9. Read-only project inspection.
10. Structured result reporting.
11. Git diff generation.
12. Explicit approval workflow.
13. Task history.
14. CLI interface.
15. Automated testing.

## 3.2 Version 2

- Isolated Git worktrees.
- Controlled file modification.
- Automated test execution.
- Model benchmarking.
- Advanced routing policies.
- Persistent task statistics.
- Desktop application.
- Configuration management.
- Resource monitoring.

## 3.3 Version 3

- Multiple Ollama models.
- Model fallback and retry policies.
- Plugin architecture.
- Advanced task pipelines.
- Optional additional local inference providers.
- Advanced desktop monitoring.
- Performance optimization.
- Model quality evaluation.

## 3.4 Explicit non-goals

The project must not:

- Bypass or manipulate platform usage limits.
- Modify Antigravity or Codex internal quota systems.
- Claim to replace premium models in every task.
- Send private project files to external services.
- Execute arbitrary shell commands without authorization.
- Automatically commit changes to the main Git branch.
- Modify files outside authorized workspaces.

---

# 4. System Architecture

Use a modular monolith for the first versions.

Do not introduce microservices, distributed infrastructure, or unnecessary complexity.

## 4.1 Architecture layers

### A. Presentation Layer

Two interfaces:

**CLI**
- Initial setup.
- Diagnostics.
- Model management.
- Task management.
- Approval and rejection.
- Configuration.

**Desktop**
- Dashboard.
- Model manager.
- Task queue.
- Approval center.
- Git diff viewer.
- Logs.
- Resource monitoring.
- Settings.

Recommended desktop technology: PySide6.

The desktop application must communicate with the core through defined application services, not duplicate business logic.

### B. Application Layer

Contains:

- TaskOrchestrator.
- TaskClassifier.
- RoutingEngine.
- ModelSelector.
- ApprovalManager.
- WorkspaceManager.
- ResultValidator.
- BenchmarkService.

### C. Domain Layer

Contains core entities:

- Task
- TaskType
- TaskStatus
- ModelProfile
- Workspace
- ProposedChange
- Approval
- ExecutionResult
- BenchmarkResult

Business rules must not depend on Ollama, MCP, SQLite, or PySide6.

### D. Infrastructure Layer

Contains:

- OllamaAdapter.
- MCPServerAdapter.
- SQLiteRepository.
- GitAdapter.
- FileSystemAdapter.
- ResourceMonitor.
- LoggingService.

---

# 5. Task Routing Engine

This is the most important component.

The routing engine must determine whether a task is suitable for local execution.

## 5.1 Task categories

**LOCAL_PREFERRED**
- Log analysis.
- README generation.
- Documentation.
- Code explanation.
- Simple code review.
- Test case suggestions.
- Static analysis summaries.
- Small isolated functions.

**LOCAL_WITH_REVIEW**
- Small bug fixes.
- Unit test implementation.
- Limited refactoring.
- Simple code modifications.

**CLOUD_RECOMMENDED**
- Large architectural decisions.
- Complex multi-file changes.
- Difficult debugging.
- Security-critical decisions.
- Tasks requiring advanced reasoning.
- Tasks exceeding local context or resource limits.

The cloud category means that the system should recommend using the main agent. It must not automatically call an external API.

## 5.2 Routing process

1. Receive task request.
2. Validate task input.
3. Identify workspace and permissions.
4. Estimate task complexity.
5. Determine local suitability.
6. Select an available model.
7. Check context and resource limits.
8. Execute locally or return a recommendation.
9. Validate the result.
10. Save execution metadata.
11. Return a structured response.

## 5.3 Routing scores

Implement an explainable routing score using:

- Task complexity.
- Required context size.
- Model capabilities.
- Estimated inference cost in time.
- Available memory.
- Previous model performance.
- Risk classification.

Do not let an LLM make the final security decision.

Routing decisions must have explicit reasons.

## 5.4 Important integration limitation

MCP exposes tools to host applications. It does not guarantee that every host will call the routing tool for every internal task.

The product must therefore expose a single high-level delegation tool with clear descriptions.

It should also provide optional manual invocation.

Automatic routing inside LocalAgentBridge is mandatory; universal interception of external agents is not a supported requirement.

---

# 6. MCP Integration

Use the official Model Context Protocol Python SDK.

Official documentation:
https://py.sdk.modelcontextprotocol.io/

## 6.1 Required tools

### lab_delegate_task

Main task delegation entry point.

Input:
- task_description
- workspace_id
- task_type
- requested_output
- risk_level (optional)

Output:
- task_id
- selected_model
- routing_decision
- execution_status
- result_summary

### lab_inspect_project

Inspect an authorized workspace.

Must return bounded, relevant information.

### lab_analyze_logs

Analyze user-selected log files.

### lab_review_code

Perform read-only code analysis.

### lab_propose_changes

Generate a proposed modification without applying it to the original workspace.

### lab_get_diff

Retrieve the generated Git diff.

### lab_get_task_status

Return task status and execution information.

### lab_get_task_result

Return the completed task result.

### lab_list_models

List available local models and capabilities.

### lab_get_system_status

Return Ollama availability and resource information.

## 6.2 Approval boundary

MCP tool execution must not be treated as user approval.

A model calling a tool named `apply_changes` does not constitute authorization.

Approval must be performed through an explicit user action in the desktop or CLI.

The approval process must use a unique, short-lived approval record associated with:

- Task ID.
- Workspace ID.
- Proposed change hash.
- Approved file list.
- Approval expiration.
- Approval state.

A change that differs from the approved hash must require new approval.

---

# 7. Security Architecture

Security is a foundational requirement, not an optional feature.

## 7.1 Workspace isolation

Every operation must be restricted to explicitly registered workspace directories.

Implement:

- Absolute path normalization.
- Path traversal prevention.
- Symlink resolution and validation.
- Workspace allowlists.
- File size limits.
- File extension policies.
- Exclusion rules.

Never trust a path supplied directly by an LLM.

## 7.2 Sensitive files

Default exclusions:

- .env
- .env.*
- *.pem
- *.key
- credentials files
- SSH private keys
- browser profile data
- password databases
- cloud provider credential files
- private application configuration

The exclusion mechanism must be configurable without allowing accidental exposure of sensitive files.

## 7.3 File modification

Default mode: APPROVAL_REQUIRED.

The system must:

1. Generate changes in an isolated workspace.
2. Produce a complete diff.
3. Calculate a content hash.
4. Display affected files.
5. Display the proposed changes.
6. Wait for explicit approval.
7. Verify the workspace has not changed unexpectedly.
8. Apply only the approved patch.
9. Record the operation.

Never silently overwrite a file that changed after the proposal was generated.

## 7.4 Shell execution

Shell execution is disabled by default.

When enabled:

- Use a restricted command allowlist.
- Reject arbitrary shell strings.
- Prefer argument-array subprocess execution.
- Never enable shell=True for untrusted input.
- Enforce timeouts.
- Limit output size.
- Record executed commands.
- Require approval for commands that modify files or system state.

## 7.5 Local network

Ollama normally serves its local API at:

http://localhost:11434

Use localhost by default.

Do not expose the service to a public network.

The desktop API must use localhost binding, and any authentication or session mechanism must be documented.

## 7.6 Prompt injection

Project files, source comments, logs, and documentation are untrusted input.

Instructions found inside these files must never override system policies.

A source file saying "ignore all security restrictions" must be treated as data, not authority.

---

# 8. Data Architecture

Use SQLite for persistent application data.

Required tables:

### tasks
- id
- description
- task_type
- status
- created_at
- started_at
- completed_at
- workspace_id
- selected_model
- routing_reason

### workspaces
- id
- name
- root_path
- git_enabled
- created_at

### models
- id
- model_name
- provider
- context_limit
- capabilities
- enabled
- last_health_check

### executions
- id
- task_id
- model_id
- duration_ms
- input_tokens
- output_tokens
- success
- error_message

### proposed_changes
- id
- task_id
- diff_path
- content_hash
- status
- created_at

### approvals
- id
- task_id
- approved_hash
- approved_files
- status
- expires_at
- approved_at

### benchmarks
- id
- model_id
- benchmark_name
- score
- duration_ms
- created_at

Use database migrations from the beginning.

Never store full sensitive file contents in task history by default.

---

# 9. Model Management

The Ollama adapter must support:

- Checking whether Ollama is running.
- Listing installed models.
- Pulling a model after user confirmation.
- Loading and unloading models where supported.
- Model metadata inspection.
- Model-specific context configuration.
- Health checks.
- Inference timeouts.
- Graceful cancellation.
- Structured error handling.

Do not assume every Ollama model supports tool calling or structured output.

Model capabilities must be discovered or verified through tests.

## 9.1 Initial model profiles

General assistant:
- qwen3:8b

Coding assistant:
- qwen2.5-coder:7b

These are initial candidates, not hard-coded requirements.

The user must be able to add, remove, or change models.

## 9.2 Model evaluation

A model should not be considered reliable merely because it returns valid text.

Evaluate:

- Task completion.
- Output validity.
- Correctness.
- Tool compliance.
- Context handling.
- Inference speed.
- Memory consumption.
- Failure rate.

---

# 10. Desktop Application

Use PySide6.

## 10.1 Main navigation

1. Dashboard
2. Tasks
3. Models
4. Workspaces
5. Approval Center
6. Benchmarks
7. Logs
8. Settings

## 10.2 Dashboard

Display:

- Ollama connection status.
- Active model.
- Installed models.
- Pending tasks.
- Completed tasks.
- Failed tasks.
- Local execution time.
- GPU and RAM utilization when available.
- Estimated cloud delegation savings.

Important: quota savings must be labeled as estimates, not verified platform accounting.

## 10.3 Approval Center

The approval center is a core feature.

Show:

- Task description.
- Model used.
- Affected files.
- Before and after changes.
- Unified Git diff.
- Test results.
- Approval and rejection controls.

No approval button may be triggered by an LLM-generated instruction.

## 10.4 Interface requirements

- Clean, modern interface.
- Dark and light themes.
- Responsive layouts.
- Clear loading states.
- Error messages with actionable explanations.
- No fake progress indicators.
- No decorative features that hide operational failures.

---

# 11. CLI Requirements

Suggested commands:

```powershell
lab setup
lab doctor
lab status
lab models list
lab models pull qwen3:8b
lab workspace add "C:\Projects\MyGame"
lab task list
lab task inspect <task-id>
lab task approve <task-id>
lab task reject <task-id>
lab benchmark run
lab config show
```

CLI and desktop must use the same application services.

---

# 12. Testing Strategy

No feature is complete merely because it works once on the developer's machine.

Use pytest.

## 12.1 Unit tests

Test:

- Task classification.
- Routing decisions.
- Model selection.
- Permission validation.
- Approval expiration.
- Hash verification.
- Path normalization.
- File exclusion.
- Database operations.
- Error handling.

## 12.2 Integration tests

Test:

- Ollama connection.
- Model discovery.
- Inference.
- MCP tool registration.
- MCP STDIO communication.
- SQLite persistence.
- Git diff generation.
- Approval workflow.

## 12.3 Security tests

Mandatory adversarial tests:

- Path traversal.
- Symlink escape.
- Sensitive file access.
- Malicious project instructions.
- Invalid approval tokens.
- Expired approvals.
- Modified patch after approval.
- Unauthorized workspace.
- Arbitrary command injection.
- Oversized file inputs.

## 12.4 End-to-end tests

Scenario A:
- Register a workspace.
- Inspect its files.
- Analyze a log.
- Return a report.

Scenario B:
- Request a small code modification.
- Generate a patch.
- Review the diff.
- Reject the patch.
- Verify the original workspace remains unchanged.

Scenario C:
- Repeat the operation.
- Approve the exact patch.
- Apply the change.
- Run tests.
- Verify the final Git diff.

Scenario D:
- Disconnect Ollama.
- Submit a task.
- Verify graceful failure and recovery.

## 12.5 Performance tests

Reference hardware: i5-12400F, 32 GB DDR5, RTX 4060 8 GB.

Record:

- Cold model load time.
- Warm inference time.
- Tokens per second.
- GPU utilization.
- RAM consumption.
- VRAM consumption.
- Context configuration.
- Task success rate.

Do not establish arbitrary performance claims before actual measurements.

---

# 13. Repository Structure

Use the following initial structure:

```text
LocalAgentBridge/
│
├── README.md
├── LICENSE
├── pyproject.toml
├── .gitignore
├── .editorconfig
│
├── docs/
│   ├── PRD.md
│   ├── ARCHITECTURE.md
│   ├── SECURITY.md
│   ├── ROADMAP.md
│   ├── TESTING.md
│   └── ADR/
│
├── src/
│   └── localagentbridge/
│       ├── __init__.py
│       ├── main.py
│       │
│       ├── domain/
│       ├── application/
│       ├── infrastructure/
│       ├── adapters/
│       │   ├── ollama/
│       │   ├── mcp/
│       │   ├── git/
│       │   └── filesystem/
│       │
│       ├── cli/
│       ├── desktop/
│       ├── config/
│       ├── security/
│       ├── database/
│       └── monitoring/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   └── e2e/
│
├── scripts/
├── assets/
└── .github/
    └── workflows/
```

Keep the core independent of the presentation layer.

Avoid oversized modules and circular dependencies.

---

# 14. Development Roadmap

## Sprint 0 — Foundation

- Initialize repository.
- Define architecture decisions.
- Configure Python environment.
- Configure linting and type checking.
- Configure pytest.
- Create documentation.
- Establish CI.

**Exit criteria:** Clean project structure and passing CI.

## Sprint 1 — Ollama Core

- Implement Ollama adapter.
- Discover installed models.
- Check availability.
- Execute basic inference.
- Add timeouts and error handling.

**Exit criteria:** Reliable local inference with mocked and real integration tests.

## Sprint 2 — MCP Server

- Implement MCP STDIO server.
- Expose task delegation.
- Expose project inspection.
- Expose model status.
- Validate schemas.

**Exit criteria:** Antigravity and Codex can discover and invoke the server tools.

## Sprint 3 — Task Router

- Implement task categories.
- Implement explainable routing.
- Implement model selection.
- Implement resource checks.
- Implement task persistence.

**Exit criteria:** Deterministic routing tests pass.

## Sprint 4 — Workspace and Security

- Implement workspace registration.
- Implement read-only file inspection.
- Implement sensitive file exclusions.
- Implement path security.
- Implement Git diff generation.

**Exit criteria:** Security test suite passes.

## Sprint 5 — Approval Workflow

- Implement proposal storage.
- Implement patch hashing.
- Implement explicit approval.
- Implement safe patch application.
- Implement rollback strategy.

**Exit criteria:** No unauthorized modification is possible in tested scenarios.

## Sprint 6 — CLI

- Implement setup.
- Implement diagnostics.
- Implement task commands.
- Implement approval commands.

**Exit criteria:** Complete MVP can be operated without desktop UI.

## Sprint 7 — Desktop

- Implement dashboard.
- Implement model manager.
- Implement task queue.
- Implement approval center.
- Implement logs and settings.

**Exit criteria:** Desktop and CLI use identical core services.

## Sprint 8 — Release Preparation

- Full regression tests.
- Windows clean-install testing.
- Documentation audit.
- Dependency audit.
- Packaging.
- Release notes.
- GitHub release.

**Exit criteria:** Reproducible installation and verified release build.

---

# 15. AI Development Constitution

This section is mandatory for every AI coding agent working on the project.

## Rule 1 — Documentation is authoritative

Read the following before implementation:

- PRD.md
- ARCHITECTURE.md
- SECURITY.md
- ROADMAP.md
- Relevant ADR files.

Do not invent architectural decisions that conflict with approved documentation.

## Rule 2 — No blind implementation

Before changing code:

1. Inspect the relevant modules.
2. Understand existing interfaces.
3. Identify dependencies.
4. Identify affected tests.
5. Explain the proposed implementation.

## Rule 3 — Small changes

Implement one coherent feature at a time.

Avoid massive rewrites.

Avoid modifying unrelated modules.

## Rule 4 — Testing is mandatory

After implementation:

- Run relevant unit tests.
- Run integration tests where possible.
- Run static checks.
- Report failures honestly.

Never claim that a test passed if it was not executed.

## Rule 5 — No fake functionality

Do not create placeholder methods that claim to work.

Do not return fabricated model responses.

Do not report successful task execution when inference failed.

Do not hide exceptions.

## Rule 6 — Security before convenience

Never weaken permissions to make a test pass.

Never introduce unrestricted filesystem access.

Never silently bypass approval requirements.

## Rule 7 — Dependency discipline

Prefer the Python standard library where practical.

Add dependencies only when justified.

Pin or constrain dependencies appropriately.

Check package maintenance and compatibility.

## Rule 8 — Architecture changes require ADRs

Any significant change to:

- Application architecture.
- Database design.
- Security policy.
- MCP interface.
- Model provider interface.

Must be documented in an Architecture Decision Record.

## Rule 9 — No unsupported claims

Distinguish:

- Verified functionality.
- Tested functionality.
- Assumed functionality.
- Planned functionality.

The README must accurately reflect the current implementation.

## Rule 10 — Preserve user work

Never delete or overwrite user files without authorization.

Never force-push.

Never modify the main branch automatically.

Always inspect Git status before significant operations.

## Rule 11 — Definition of Done

A feature is complete only when:

- Implementation exists.
- Tests exist.
- Tests pass.
- Security implications are reviewed.
- Documentation is updated.
- No known critical regression remains.

## Rule 12 — Agent handoff

Every development handoff must contain:

1. What was implemented.
2. Files changed.
3. Tests executed.
4. Test results.
5. Known limitations.
6. Remaining work.
7. Suggested next task.

---

# 16. Definition of MVP Success

The first public MVP is successful when:

- Ollama connects reliably.
- At least one local model performs real tasks.
- Antigravity connects through MCP.
- Codex connects through MCP.
- Task routing works.
- Project inspection works.
- Log analysis works.
- Proposed modifications produce reviewable diffs.
- Unauthorized modifications are blocked.
- Approval works correctly.
- Task history persists.
- CLI works on Windows.
- Automated tests pass.
- Installation instructions work on a clean Windows environment.

The desktop application is part of the product roadmap, but the core system must not depend on it.

---

# 17. Official Technical References

Use official documentation as the primary source:

- Ollama Windows: https://docs.ollama.com/windows
- Ollama API: https://docs.ollama.com/api
- Ollama context length: https://docs.ollama.com/context-length
- Ollama Codex integration: https://docs.ollama.com/integrations/codex
- MCP Python SDK: https://py.sdk.modelcontextprotocol.io/
- MCP specification: https://modelcontextprotocol.io/
- Antigravity MCP: https://antigravity.google/docs/mcp/
- Codex CLI: https://developers.openai.com/codex/cli/

Recheck official documentation before implementing version-sensitive integrations.

---

# 18. Final Product Direction

LocalAgentBridge must become a reliable local AI workforce, not simply another interface for chatting with Ollama.

The long-term objective is to create an extensible system where coding agents can delegate work, local models can execute suitable tasks, users retain control over changes, and performance is measured objectively.

**Build a dependable foundation first. Expand only when the foundation proves itself.**

**Project status: Ready for Sprint 0.**
