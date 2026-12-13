# LocalAgentBridge (LAB)

LocalAgentBridge is a local-first task and tool bridge for Windows. It lets coding agents such as Google Antigravity or OpenAI Codex delegate bounded, well-defined work to locally hosted language models through Ollama. It offers read-only project inspection, explainable routing, and an approval-based change flow.

**Status: Tested (Sprint 0–8 core + Obsidian Vault adapter under mocked/local Windows tests).** Real Ollama / `llama-server` / SearXNG / PySide6 runtime integrations require local external services or optional `[desktop]` extras. The sprint plan is in `docs/ROADMAP.md`. The verified scope is in `docs/PRD.md`.

## What LAB is
- A bounded helper, not an autonomous agent platform.
- An MCP STDIO server for host agents, a command-line interface (CLI), and later a minimal desktop front end.
- Local-first. No paid LLM API is required. Model weights and binaries are never downloaded automatically.

## What LAB is not
- It does not control what a host agent does. Hosts decide whether to call LAB, and they keep their own permissions (`docs/SECURITY.md` §1).
- It has no generic shell, no test runner, and no approval tool exposed to hosts.
- It does not change or bypass host quotas.

## Platform
- Windows 11 x64 is the primary target. Windows 10 x64 is supported only while the device is covered by Microsoft's consumer Extended Security Updates (`docs/PRD.md` §4).
- Python 3.12.

## Documents

| Document | Purpose |
|---|---|
| `AGENTS.md` | Rules for AI coding agents. Read first. |
| `docs/PRD.md` | Product scope, requirements and acceptance criteria |
| `docs/ARCHITECTURE.md` | Components, boundaries, trust model, package layout |
| `docs/SECURITY.md` | Mandatory security controls and residual risks |
| `docs/ROADMAP.md` | Sprint sequence and exit criteria |
| `docs/TESTING.md` | Test strategy and required security tests |
| `docs/DEVELOPMENT.md` | Environment, dependencies, release procedure |
| `docs/SPRINT0_PROMPT.md` | Master prompt for the Sprint 0 implementation agent |
| `docs/ADR/` | Architecture decisions and their status |
| `docs/CHANGELOG.md` | Revision history |

## Licence
Not yet decided. The MIT licence is proposed. The `LICENSE` file in this revision is a candidate pending owner approval. Third-party components are listed in `THIRD_PARTY_NOTICES.md`.

## Status labels
Each capability is labelled **Planned**, **Implemented**, **Tested** or **Verified**. Release notes list only Tested or Verified capabilities, and only after the checks have run. Core modular monolith capabilities (CLI, provider adapters, ADR-007 path safety, ADR-001 8-gate routing, ADR-002 MCP STDIO, ADR-005 egress policy, SSRF/skills, ADR-004 approval/apply, SQLite FTS5, thin desktop presenter, and ADR-011 read-only Obsidian Vault adapter) are **Tested** via deterministic CI/unit/security suites; live external host/Ollama/PySide6 runs remain **Implemented** pending live environment verification.
