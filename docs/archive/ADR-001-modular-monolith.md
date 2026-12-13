> ARCHIVED, SUPERSEDED. Do not implement from this document. See docs/ADR/ADR-000-documentation-hierarchy.md and docs/ARCHITECTURE.md §1.

# ADR-001: Modular monolith for the MVP

- Status: Accepted (superseded into docs/ARCHITECTURE.md §1)
- Date: 2026-12-10

## Context

The MVP must remain maintainable on a single Windows PC and within free AI coding-agent quotas. Distributed services would add operational and debugging cost without a demonstrated need.

## Decision

Use one Python application/package with explicit domain, application, ports, and infrastructure boundaries. Add modules only when their sprint begins. Do not introduce microservices, brokers, Kubernetes, or distributed orchestration in the MVP.

## Consequences

- Easier local installation and debugging.
- Provider and tool adapters remain replaceable behind small interfaces.
- Module boundaries and dependency direction require tests and review.
- Split into processes only for a justified security or lifecycle boundary.
