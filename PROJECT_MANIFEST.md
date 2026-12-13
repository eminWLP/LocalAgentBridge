# Project Manifest

| Area | Status | Source of truth |
|---|---|---|
| Product scope | Baseline approved | `docs/PRD.md` |
| Architecture | Baseline approved | `docs/ARCHITECTURE.md` |
| Security | Mandatory baseline | `docs/SECURITY.md` |
| Roadmap | Sprint 0–8 + Obsidian Vault (`ADR-011`) implemented & tested | `docs/ROADMAP.md` |
| AI workflow | Active | `docs/AI_WORKFLOW.md` |
| Agent rules | Active | `AGENTS.md` |
| Testing | Active strategy | `docs/TESTING.md` |
| Development | Active guide | `docs/DEVELOPMENT.md` |
| Host setup | Antigravity / Codex STDIO guide | `docs/HOST_SETUP.md` |
| ADR-000 | Accepted | `docs/ADR/ADR-000-documentation-hierarchy.md` |
| ADR-001 | Accepted | `docs/ADR/ADR-001-routing-taxonomy.md` |
| ADR-002 | Accepted | `docs/ADR/ADR-002-mcp-contract.md` |
| ADR-009 | Accepted | `docs/ADR/ADR-009-eminbrain-boundary.md` |
| ADR-011 | Accepted | `docs/ADR/ADR-011-obsidian-vault-adapter.md` |

## Current implementation boundary

Core modular monolith (`domain`, `ports`, `application`, `infrastructure`, `mcp`, `tools`, `skills`, `cli`, `desktop` presenter, and read-only Obsidian Vault adapter) is implemented and verified with automated tests (`ruff`, `mypy --strict`, `pytest`). Live external runtime integrations (Ollama daemon, `llama-server`, SearXNG, PySide6 GUI, and host MCP connection) require those external binaries/services on the target PC.
