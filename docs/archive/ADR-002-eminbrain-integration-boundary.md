> ARCHIVED, SUPERSEDED. Do not implement from this document. See docs/ADR/ADR-009-eminbrain-boundary.md and docs/ADR/ADR-000-documentation-hierarchy.md.

# ADR-002: LocalAgentBridge as an EminBrain companion subsystem

- Status: Superseded by ADR-009
- Date: 2026-12-10

## Context

The product vision includes EminBrain, a personal second-brain application for notes, documents, memory, research, and personal knowledge retrieval. LocalAgentBridge (LAB) is a separate local-first bridge for local model inference, MCP delegation, bounded tools, and approval-controlled file changes.

## Decision

Keep LAB independently installable and testable. Treat it as a companion subsystem that EminBrain may integrate with through documented interfaces. The initial intended integration is LAB's MCP STDIO server for compatible agent hosts. A narrow localhost API may be considered only after a separate threat-model and ADR review.

EminBrain must not directly access LAB's internal database, bypass its permission policy, or treat an LLM/MCP call as user approval. LAB's explicit approval boundary remains authoritative for file changes.

## Consequences

- LAB can be developed and released without waiting for the EminBrain UI.
- EminBrain can use LAB capabilities without absorbing its security-sensitive internals.
- Cross-project contracts, version compatibility, and installation UX must be documented before integration is implemented.
- This ADR does not add EminBrain features to LAB's Sprint 0 scope.
