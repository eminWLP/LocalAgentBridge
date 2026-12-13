# ADR-008: PySide6 licensing and distribution obligations

- **Status:** Accepted (verification pending)
- **Date:** 2026-12-10

## Context

The earlier architecture document stated that PySide6 Community Edition is available under LGPLv3 or GPLv3 terms, and it referred to this ADR number. On 2026-12-10 the PyPI metadata for PySide6 (version 6.12.1) declared no licence field and no licence classifier. The claim therefore could not be verified from that source.

## Decision

- Before any desktop build is distributed, verify the licence terms from Qt's official licensing information. Record the source URL, the date and the terms that were verified.
- Satisfy the obligations of the licence that applies, and record them in `THIRD_PARTY_NOTICES.md` only after verification.
- Packaging of the desktop (Sprint 7) is blocked until this ADR is Accepted.

## Consequences

Development can use PySide6 before this ADR is accepted. Distribution cannot.

## Verification

The recorded source, URL and date, plus the owner's review.
