# Changelog

## 0.1.0 — 2026-12-13

- **Foundation (Sprint 0):** Modular monolith layout (`domain`, `ports`, `application`, `infrastructure`, `mcp`, `tools`, `skills`, `cli`, `desktop`), Python 3.12 packaging, Windows CI, `config.toml` loader, and accepted ADRs (`ADR-000`–`ADR-011`).
- **Providers (Sprint 1):** `ModelProvider` port, `OllamaProvider` with `ADR-010` runtime allowlist, CLI-only interactive `lab models pull`, and optional `LlamaCppProvider`.
- **Workspace & Routing (Sprint 2):** `ADR-007` Windows path safety (traversal, UNC, device, ADS, reserved names + superscripts, reparse points, broken symlinks, junctions, 8.3 short names, hard links, post-open TOCTOU verification), default exclusions (`.env*`, keys, `.git/**`, `.obsidian/**`), `ADR-001` deterministic 8-gate router, tool registry, and resource monitor.
- **MCP STDIO & Egress (Sprint 3):** Canonical 9-tool MCP STDIO server (`ADR-002`) with strict schemas (`max_files: integer`) and `ADR-005` egress filtering (`metadata` default, `summary`, redacted 4 KiB `excerpts` opt-in).
- **Search, SSRF & Skills (Sprint 4):** `SearxngClient`, IP-pinned `safe_fetch_url` with `gzip`/`deflate` size & ratio limits, and inert Agent Skills discovery (`SKILL.md` + `labbridge.toml`).
- **Approvals & Git (Sprint 5 & ADR-006):** `R0`–`R3` risk policy, SQLite-persisted `ApprovalService` with `ADR-007` path validation, staging artifacts (7-day retention), interactive CLI `review`/`approve`/`reject`/`apply`, and optional hardened Git (`--no-optional-locks`, `SE_GROUP_OWNER` SID support on Windows).
- **CLI, Persistence & Logging (Sprint 6):** SQLite schema v3 with FTS5 safe query quoting, `lab doctor`, `lab history`, `lab search`, `lab clear-history`, `lab prune`, redacted `lab export`, and `RotatingFileHandler` with `RedactionFilter`.
- **Desktop & Obsidian Vault (Sprint 7, 8 & ADR-011):** `DesktopPresenter` + optional PySide6 console (`Status`, `Tasks`, `Approvals & Diff` tabs), read-only Obsidian Vault adapter (`[[wikilinks]]`, `#tags`, UTF-8 BOM-safe frontmatter, FTS5 `ObsidianVaultIndex`), verified `THIRD_PARTY_NOTICES.md` & `ADR-008`, and all 57/57 `TESTING.md` §4 security tests.
