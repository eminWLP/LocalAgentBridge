# Changelog

## 0.3.0-draft (2026-12-10): documentation revision after independent audit

This revision contains no implementation code. It responds to the audit findings. Audit IDs (LAB-AUDIT-nnn) refer to the audit report.

### Changed
- Documents placed under `docs/`, matching the paths that AGENTS.md references (LAB-AUDIT-009).
- Canonical MCP tool list fixed at nine tools. Retired names removed (ADR-002; audit matrix).
- Canonical task category enum. The `destination` field is removed (ADR-001; audit matrix).
- Generic shell forbidden in every document. Archived constitution §7.4 retired (ADR-003; LAB-AUDIT-002).
- Test execution removed from MVP. End-to-end scenario reworded (ADR-003; LAB-AUDIT-006).
- Host agents declared as external principals that are untrusted sources of input (SECURITY §1; ARCHITECTURE §2; LAB-AUDIT-003).
- Egress modes added, with `metadata` as the default (ADR-005; LAB-AUDIT-004).
- Approval procedure: hash-bound CLI approval, interactive confirmation, and a record that carries the fields required by SECURITY §4 (ADR-004; LAB-AUDIT-005).
- Risk classes R0 to R3 for changed files (SECURITY §4.1; LAB-AUDIT-008).
- Git invocation hardened and disabled by default (ADR-006; LAB-AUDIT-007).
- Windows path rules extended to cover hard links, short names, case, file identity and the final-path check (ADR-007; LAB-AUDIT-015).
- Outbound URL and local endpoint policy (ADR-010; LAB-AUDIT-013, LAB-AUDIT-014).
- Ollama runtime endpoint allowlist. Model pull limited to the CLI (ADR-010; LAB-AUDIT-013).
- Non-loopback endpoints refused by default, instead of only warned (SECURITY §9; LAB-AUDIT-014).
- Canonical package structure. Monitoring module and resource status defined (ARCHITECTURE §3 and §14; LAB-AUDIT-018).
- Database, staging and logs placed in a non-roaming folder (ARCHITECTURE §11). New in this revision.
- Sprint sequence unified in ROADMAP, with Sprint 8 added (audit matrix: sprint order).
- Platform statement: Windows 11 primary, Windows 10 only under consumer ESU (LAB-AUDIT-012).
- Free host-plan wording qualified (LAB-AUDIT-011).
- Retention defaults stated (SECURITY §10; LAB-AUDIT-017).
- Status labels for claims defined in the README (LAB-AUDIT-022).
- Commit author e-mail guidance added to DEVELOPMENT (LAB-AUDIT-023).

### Added
- `docs/TESTING.md`, `docs/DEVELOPMENT.md` and `docs/CHANGELOG.md`.
- `docs/ADR/` with ADR-000 to ADR-010. All are Proposed.
- `docs/archive/README.md`.
- Candidate `LICENSE` (MIT) and `THIRD_PARTY_NOTICES.md`, pending owner decision D1 (LAB-AUDIT-010).

### Archived
- `LocalAgentBridge.md` (v0.1.0) is archived and has no authority. Its still-valid rules are carried into `AGENTS.md` and `docs/TESTING.md`.

### Not changed
- `docs/AI_WORKFLOW.md`: content unchanged. It moves under `docs/`.

### Not addressed in this revision
- LAB-AUDIT-001: the implementation is not in the repository. The owner must supply or push it.
- LAB-AUDIT-023: the existing commit history is not rewritten. This is an owner decision.
- PySide6 licence verification (ADR-008).
- Owner decisions D1 to D10 (PRD §12).
