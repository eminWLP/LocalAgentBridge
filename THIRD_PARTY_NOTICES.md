# Third-Party Notices

**Status:** Licences verified on 2026-12-10 against upstream `LICENSE` files or PyPI metadata, except where marked. Re-verify before each release.

| Component | Use in LAB | Licence | Bundled by LAB? | Verification |
|---|---|---|---|---|
| Ollama | Optional external model server; default provider | MIT | No | Upstream LICENSE |
| llama.cpp (`llama-server`) | Optional external model server | MIT | No | Upstream LICENSE |
| MCP Python SDK (`mcp`) | Python dependency of the MCP server | MIT | Yes, as a dependency | Upstream LICENSE; latest on PyPI 2.3.0 |
| Qdrant | Optional vector store (post-MVP) | Apache-2.0 | No | Upstream LICENSE |
| SearXNG | Optional external metasearch service | AGPL-3.0 | No | Upstream LICENSE |
| PySide6 (Qt for Python) | Desktop front end (Sprint 7) | **Not yet verified.** PyPI metadata declares no licence. | Yes, from Sprint 7 | Pending: Qt official licensing information (ADR-008) |

## Models

LAB does not distribute model weights. Each model has its own licence, and the user must review the licence of any model they download. Candidate models in PRD §9.1 are checked before any documentation recommends them.

## Notes

- SearXNG is used only as a separately installed service. LAB does not modify or bundle it. Anyone who runs a modified SearXNG as a network service must review the AGPL-3.0 obligations for that deployment. This file is not legal advice.
- Ollama and llama.cpp are external programs. LAB does not bundle or install them.
