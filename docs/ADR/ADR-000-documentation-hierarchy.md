# ADR-000: Documentation hierarchy and archive policy

- **Status:** Accepted
- **Date:** 2026-12-10
- **Owner decision:** Approve the hierarchy below.

## Context

Three documents claimed authority over implementation: the v0.1.0 constitution (`LocalAgentBridge.md`), PRD 0.2.0 and `AGENTS.md`. They disagreed on scope, task categories, tool names, sprint order and package layout. AI coding agents follow whichever document they read first.

## Decision

Authority is assigned by topic:

1. **PRD:** product scope and acceptance criteria.
2. **ARCHITECTURE:** components, boundaries and package layout.
3. **SECURITY:** mandatory controls. It prevails over every other document on any safety conflict.
4. **ROADMAP:** sprint sequence and exit criteria.
5. **ADRs:** decisions. An Accepted ADR overrides the text it names. A Proposed ADR is not binding.
6. **TESTING, DEVELOPMENT and AGENTS:** process.
7. **`docs/archive/`:** no authority.

When two documents conflict, the agent reports the conflict and stops on that point. It does not choose silently. Every document states its version, date and status. A document that describes a feature is not evidence that the feature works.

## Consequences

- Archived documents keep their history and have no authority.
- The consistency check (TESTING §6) enforces references and canonical names.
- The owner moves a Proposed ADR to Accepted.

## Verification

Manual review at each sprint exit, until the consistency check is implemented.

## Open questions

Owner approval of this hierarchy.
