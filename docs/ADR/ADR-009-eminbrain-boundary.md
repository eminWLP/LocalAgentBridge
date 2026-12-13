# ADR-009: EminBrain integration boundary

- **Status:** Accepted
- **Date:** 2026-12-10
- **Owner decision:** D8 (integration timing).

## Context

EminBrain is a separate personal knowledge system. LAB is separate infrastructure for local models and tools. No document defined how the two may interact. Personal notes are sensitive data.

## Decision

- LAB and EminBrain remain separate products. LAB works without EminBrain, and EminBrain works without LAB.
- Integration is post-MVP. It goes only through LAB's documented local interface (an MCP client direction, or loopback HTTP as ADR-010 requires), and only for sources that the user explicitly allows.
- Neither product reads the other's database, files or approval store.
- EminBrain cannot approve, apply, reject or change LAB policy.
- LAB's exclusions and egress rules apply to every request that comes from EminBrain.
- Every request from EminBrain carries a local client token, and LAB records that token in the audit log.

## Consequences

No integration code is written before this ADR is Accepted. The MCP client direction stays deferred (ARCHITECTURE §2).

## Verification

Integration tests, after acceptance.
