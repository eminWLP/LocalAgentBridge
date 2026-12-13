# ADR-008: PySide6 licensing and distribution obligations

- **Status:** Accepted
- **Date:** 2026-12-13

## Context

The earlier architecture document stated that PySide6 Community Edition is available under LGPLv3 or GPLv3 terms, and it referred to this ADR number. On 2026-12-10 the PyPI metadata for PySide6 declared no licence field.

On 2026-12-13, licensing terms were verified against the official Qt for Python documentation (`https://doc.qt.io/qtforpython-6/`): PySide6 is dual-licensed under Open Source (**LGPLv3** / **GPLv3** / **GPLv2**) and **Commercial** licences. LGPLv3 requires dynamic linking, end-user ability to replace Qt shared libraries, attribution, and inclusion of LGPLv3/GPLv3 licence texts; GPL-only Qt modules must not be imported unless distributing under GPLv3.

## Decision

- Keep `PySide6` as an optional extra (`[project.optional-dependencies] desktop = ["PySide6>=6.8,<7"]`) so LAB's core distribution stays pure Python stdlib.
- Use only LGPLv3-compatible `QtWidgets` modules in `desktop/app.py`.
- Before distributing any frozen binary bundle containing PySide6, include LGPLv3/GPLv3 notices and preserve replaceable shared Qt libraries.
- Recorded verification details in `THIRD_PARTY_NOTICES.md`.

## Consequences

`desktop/` remains optional and compliant with LGPLv3 obligations.

## Verification

Verified on 2026-12-13 against `https://doc.qt.io/qtforpython-6/` and recorded in `THIRD_PARTY_NOTICES.md`.
