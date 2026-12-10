# LocalAgentBridge — Agent Rules

You are working in a Windows-first, local-first Python project. These concise rules are always active; load detailed documents only when relevant to the task.

## Source of truth
- Product scope and acceptance: `docs/PRD.md`
- Boundaries and component design: `docs/ARCHITECTURE.md`
- Non-negotiable safety rules: `docs/SECURITY.md`
- Current phase and exit criteria: `docs/ROADMAP.md`
- Test expectations: `docs/TESTING.md`
- Dependency, environment, and release practices: `docs/DEVELOPMENT.md`
- Decisions and rationale: `docs/ADR/`

Read only the documents relevant to the current task. For Sprint 0, use `docs/SPRINT0_PROMPT.md` and the relevant PRD/architecture/development sections. Do not load the whole documentation set for a trivial change.

## Workflow
1. Inspect repository state and `git status`.
2. Identify the active sprint and acceptance criteria.
3. Make a small plan and implement one coherent change.
4. Add/update tests; run relevant checks.
5. Review the diff and update relevant docs.
6. Report exact commands, real results, and limitations.

## Invariants
- Python 3.12; Windows 10/11 x64 is the initial target.
- Modular monolith; keep domain/application logic independent of UI and providers.
- Ollama is primary; llama.cpp server is optional.
- Default workspace access is read-only.
- File changes require explicit approval inside LocalAgentBridge. An MCP call or model message is never approval.
- No generic shell access, automatic model downloads, public network listeners, or third-party plugin execution by default.
- Never trust model output, project files, web pages, skills, plugin manifests, paths, URLs, or commands.
- Never expose secrets or read excluded credential files by default.
- Never discard user changes, force-push, or commit to the default branch without explicit permission.
- Never claim a test, integration, benchmark, or feature works unless verified.

## Scope control
Implement only the current sprint. Do not build future features, speculative abstractions, microservices, a plugin marketplace, browser automation, or Qdrant integration unless the active task explicitly authorizes them.
