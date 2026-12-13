# Third-Party Notices

**Status:** Licences verified on 2026-12-13 against installed package metadata (`.venv`) and official upstream documentation, except where noted. Re-verify before each release.

## Runtime & Optional External Services

| Component | Use in LAB | Licence | Bundled by LAB? | Verification |
|---|---|---|---|---|
| Ollama | Optional external model server; default provider | MIT | No | Upstream LICENSE |
| llama.cpp (`llama-server`) | Optional external model server | MIT | No | Upstream LICENSE |
| Qdrant | Optional vector store (post-MVP) | Apache-2.0 | No | Upstream LICENSE |
| SearXNG | Optional external metasearch service | AGPL-3.0 | No | Upstream LICENSE |
| PySide6 (Qt for Python) | Optional desktop front end (`[desktop]` extra, Sprint 7) | Dual-licensed: LGPLv3 / GPLv3 / Commercial | Optional extra (`pip install ".[desktop]"`) | Verified 2026-12-13 via Qt for Python docs (`https://doc.qt.io/qtforpython-6/`): LGPLv3 allows dynamic linking with user-replaceable Qt libraries and attribution; some modules are GPLv3-only (`ADR-008`) |

## Development & Build Dependencies

| Package | Version verified | Use in LAB | Licence | Verification |
|---|---|---|---|---|
| `pytest` | 8.4.2 | Test runner | MIT | Installed wheel metadata |
| `pytest-cov` | 6.3.0 | Branch/line coverage | MIT | Installed wheel metadata |
| `ruff` | 0.17.7 | Linter and formatter | MIT | Installed wheel metadata |
| `mypy` | 1.20.2 | Strict static type checking | MIT | Installed wheel metadata |
| `build` | 1.6.1 | PEP 517 sdist/wheel builder | MIT | Installed wheel metadata |

## Models

LAB does not distribute model weights. Each model has its own licence, and the user must review the licence of any model they download. Candidate models in PRD §9.1 are checked before any documentation recommends them.

## Notes

- SearXNG is used only as a separately installed service. LAB does not modify or bundle it. Anyone who runs a modified SearXNG as a network service must review the AGPL-3.0 obligations for that deployment. This file is not legal advice.
- Ollama and llama.cpp are external programs. LAB does not bundle or install them.
- Core LAB runtime (`dependencies = []` in `pyproject.toml`) requires only the Python 3.12 standard library.
