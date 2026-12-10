# Archive

Documents in this folder have no authority.

## LocalAgentBridge.md (v0.1.0)

Title: "PRD, Technical Design & AI Development Constitution".

**Status:** Superseded by `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/ROADMAP.md`, `docs/TESTING.md`, `docs/DEVELOPMENT.md` and `AGENTS.md` (version 0.3.0-draft).

**Carried forward.** Its still-valid working rules now live in `AGENTS.md` and `docs/TESTING.md`. These rules are: no blind implementation, small changes, mandatory testing, no fake functionality, security before convenience, dependency discipline, ADRs for significant changes, no unsupported claims, preserving user work, a definition of done, and the handoff format.

**Retired.** These parts conflicted with other documents and are no longer in force: the opt-in generic shell (§7.4); test execution in MVP (§12.4, Scenario C); the second sprint sequence (§14); the second task-category set (§5.1); the second MCP tool list (§6.1); the second package layout (§13); and the approval table and CLI shape that conflict with SECURITY §4.

## How to archive the original file

From the repository root, on a feature branch:

```
git mv LocalAgentBridge.md docs/archive/LocalAgentBridge-v0.1.0.md
```

Then add this line at the top of the archived file:

> ARCHIVED, SUPERSEDED. Do not implement from this document. See docs/ADR/ADR-000-documentation-hierarchy.md.
