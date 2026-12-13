# ADR-011: Obsidian Vault Read-Only Adapter

- **Status:** Accepted
- **Date:** 2026-12-13
- **Owner decision:** Approve read-only Obsidian vault support as a gated extension (post-MVP or Sprint 2+ after foundation gates pass).

## Context

Users may store personal or project knowledge in a local Obsidian vault (Markdown files with `[[wikilinks]]`, `#tags`, and YAML frontmatter). LocalAgentBridge (LAB) can query and summarize local knowledge with local models (Ollama or `llama-server`) without sending raw notes to cloud hosts.

However, Obsidian vaults contain sensitive personal notes and a `.obsidian/` configuration directory (community plugins, workspace state, and potential sync or plugin tokens). Exposing a vault directly without LAB's path safety, exclusion rules, and egress policy would violate `docs/SECURITY.md`.

## Decision

- **Pure local Markdown adapter:** LAB reads registered Obsidian vault directories directly from the local filesystem. It does not require the Obsidian desktop app, Obsidian Local REST API, or any third-party Obsidian plugin.
- **Separation from EminBrain (`ADR-009`):** This adapter is a local workspace-style read-only source inside LAB. It does not depend on EminBrain, and EminBrain's separate boundary rules remain unchanged.
- **Read-only by default:** Vaults support only bounded reads, inventory, tag/wikilink extraction, and local search/summarization. Writing or modifying vault notes is out of scope for this ADR.
- **Explicit CLI registration:** Vaults must be registered explicitly through the LAB CLI (`lab vault register <path>`). LAB never auto-discovers vaults in user home, `Documents/`, or `%APPDATA%\obsidian`.
- **Mandatory exclusions (`SECURITY.md` §3.1):** In addition to default exclusions (`.env*`, private keys, `.git/**`, etc.), `.obsidian/**` is excluded by default before any read.
- **Windows path and identity policy (`ADR-007`):** All vault path checks go through `infrastructure/filesystem/safe_paths.py` and `file_identity.py` (no `..`, no reparse points/symlinks/junctions, hard-link count checks, post-open path verification).
- **Safe parsing & bounded reads:** YAML frontmatter is parsed safely without arbitrary object instantiation. File sizes, note counts, and response bytes are strictly bounded. Note contents, frontmatter, and wikilinks are treated as untrusted data (`SECURITY.md` §2.7).
- **Egress policy (`ADR-005`):** Default host-facing egress is `metadata` (note counts, relative paths, tags, link graph summary, hashes). `summary` and `excerpts` (4 KiB cap, redacted) require explicit per-vault opt-in.
- **MCP contract (`ADR-002`):** No new MCP tool is added to the canonical 9-tool set. Any future dedicated vault MCP tool requires an amendment to `ADR-002`.

## Consequences

- No implementation code (`domain/obsidian.py`, `ports/vault.py`, `infrastructure/obsidian/`, `application/vault_service.py`, or `cli/commands/vault.py`) is created until this ADR is **Accepted** and the required Sprint 2+ path/egress foundations exist.
- Existing Sprint 0–8 MVP exit criteria remain unchanged.

## Verification

- Path traversal, reparse-point, hard-link, and `.obsidian/**` exclusion tests on Windows.
- Safe frontmatter parser tests against adversarial YAML tags and oversized files.
- Egress policy tests verifying `metadata` default and `excerpts` opt-in/redaction/cap.
- Architecture import tests confirming `domain/` and `application/` do not import `infrastructure/obsidian/`.
