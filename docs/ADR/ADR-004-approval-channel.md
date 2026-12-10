# ADR-004: Approval channel, binding and record schema

- **Status:** Proposed
- **Date:** 2026-12-10
- **Owner decision:** D4 (expiry default).

## Context

The archived constitution's CLI approved a proposal by task ID alone. Its approvals table lacked the workspace, preimage-hash and session fields that SECURITY §4 requires. A process running as the same OS user can run the CLI.

## Decision

Commands (the CLI; the desktop calls the same service):

- `lab review <task-id>` shows the task, the model, the routing reason, the risk classes, the affected files, a bounded unified diff, the patch SHA-256 and the preimage hashes.
- `lab approve <task-id> --patch-sha256 <hash>` succeeds only if the hash matches the current proposal, the record is PENDING, and the user types the confirmation phrase that the command displays. Non-interactive approval is refused.
- `lab reject <task-id>` rejects a proposal.

Rules:

- Expiry defaults to 30 minutes and is configurable from 5 to 60 minutes.
- Approval is single-use and is consumed on successful application.
- The record fields and the apply procedure are those of SECURITY §4.2 and §4.4.
- No MCP tool, host message, skill or model output can approve, apply or reject.
- Residual risk: a same-user process can drive the CLI or modify the database. This is accepted for MVP and documented in ARCHITECTURE §16.

## Consequences

The approvals table follows SECURITY §4.2. The desktop approval view calls the same service and shows the same hash.

## Verification

The approval tests listed in TESTING §4.
