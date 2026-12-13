# Architecture Status

- Baseline architecture: approved in `docs/ARCHITECTURE.md` (ADRs 000–011 Accepted).
- Architectural style: modular monolith.
- Sprint 0–8 core + Obsidian Vault (`ADR-011`): implemented and tested with deterministic unit/integration/security suites (`ruff`, `mypy --strict`, `pytest --cov`).
- Provider adapters: `OllamaProvider` and `LlamaCppProvider` implemented and tested against mocks.
- MCP server: 9-tool canonical STDIO server (`ADR-002`) and `ADR-005` egress policy implemented and tested.
- Workspace/file tools & Obsidian Vault: `ADR-007` Windows path safety, exclusions, and read-only Obsidian adapter implemented and tested.
- Web search and safe fetch: SearXNG client, SSRF fetcher, and inert Agent Skills discovery implemented and tested.
- Persistence/migrations: SQLite + FTS5 repository and redacted logging implemented and tested.
- Desktop UI: thin `DesktopPresenter` tested; optional PySide6 shell in `desktop/app.py` (`pip install '.[desktop]'`).
- EminBrain integration: boundary recorded in `ADR-009`; no EminBrain integration code exists.

Any change to approved architecture requires a documented ADR before implementation.
