# Project Manifest

| Area | Status | Source of truth |
|---|---|---|
| Product scope | Baseline approved | `docs/PRD.md` |
| Architecture | Baseline approved | `docs/ARCHITECTURE.md` |
| Security | Mandatory baseline | `docs/SECURITY.md` |
| Roadmap | Active: Sprint 0 | `docs/ROADMAP.md` |
| AI workflow | Active | `docs/AI_WORKFLOW.md` |
| Agent rules | Active | `AGENTS.md` |
| Testing | Initial strategy | `docs/TESTING.md` |
| Development | Initial guide | `docs/DEVELOPMENT.md` |
| ADR-001 | Accepted | `docs/ADR/ADR-001-modular-monolith.md` |
| ADR-002 | Proposed | `docs/ADR/ADR-002-eminbrain-integration-boundary.md` |

## Current implementation boundary

Only package metadata, CLI help/version, immutable safe defaults, tests, and CI scaffolding exist. Provider calls, MCP, workspace access, web search, skills, plugins, patch staging/application, persistence, and UI are not implemented.
