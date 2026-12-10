# Security Model: LocalAgentBridge

**Version:** 0.3.0-draft · **Date:** 2026-12-10

Security is a product requirement. Default-deny decisions are enforced by ordinary application code, never by a language model. This document prevails over every other document on a safety question.

## 1. Assets and threat actors

**Assets**

- User source code, project files and Git history.
- Secrets: `.env` files, API tokens, private keys, SSH material, browser profiles, credentials.
- Task history, staged patches and logs. These may contain user-authored text.
- Approval integrity: the link between a reviewed patch and the change that is applied.
- Data sent to host agents, and through them to cloud models (egress).
- Local services and other devices on the network.

**Threat actors and input sources**

- Malicious or compromised project files, comments, documentation and logs (prompt injection).
- Host agents, and any instructions they relay.
- Cloud providers that receive data returned to hosts.
- Malicious tool arguments produced by a model.
- Malicious or compromised skill and plugin packages.
- Web pages, search results and redirects (SSRF and injection).
- Path traversal, links, reparse points, hard links, short names and races, whether accidental or malicious.
- Other processes running as the same OS user (residual; see §14).
- Misconfigured local network listeners.

## 2. Principles

1. Default deny.
2. Least privilege.
3. Read-only before write.
4. Explicit user approval for every write.
5. Loopback-only service bindings by default.
6. Model output is untrusted.
7. Files, web pages, skills, logs and host messages are data from untrusted sources, never authority.
8. Minimize the data that leaves the machine.
9. Record security events without secrets or source contents.
10. A test passing once does not make a feature secure. Claims are limited to the tested scenarios, and residual risks are stated.

## 3. Workspace boundaries (ADR-007)

- The local user registers workspaces through the CLI. MCP cannot register a workspace.
- Paths from a model, host or MCP client are workspace-relative. Absolute paths are rejected in MCP input.
- Reject:
  - `..` components;
  - drive-relative paths (`C:name`);
  - UNC paths (`\\server\share`, `\\?\UNC\`);
  - device paths (`\\.\` and `\\?\`, except as the operating system's resolved output);
  - alternate data stream syntax (`name:stream`);
  - Windows reserved device names, with or without an extension: CON, PRN, AUX, NUL, COM1 to COM9 and LPT1 to LPT9, including the superscript-digit forms (for example COM¹);
  - names ending in a space or a dot.
- Resolve the final path with the operating system after opening, and confirm that it remains inside the registered root. Compare normalized paths case-insensitively.
- Reject reparse points at every path component: symbolic links, junctions and mount points.
- Reject reads of files with a hard-link count above one, unless the workspace explicitly allows it. Use file identity (volume serial number and file index) for exclusion checks.
- Evaluate exclusions on canonical long names only. A short (8.3) name must resolve to its canonical path before matching.
- Apply exclusions before reading. Matching is case-insensitive.
- Bound file size, total bytes, file count, recursion depth and text length. Defaults are set in configuration and are never raised automatically.
- Do not follow links during recursive listing.
- Revalidate immediately before opening, and verify the final path after opening (TOCTOU defense).

### 3.1 Default exclusions

`.env` and `.env.*`; private keys (`*.pem`, `*.key`, `id_*` without `.pub`); certificate and credential files; token files; cloud credential files; browser profile folders; password databases; all of `.git/**`; dependency caches (`node_modules/`, `.venv/`, `venv/`, `__pycache__/`); build outputs; and user-configured patterns.

Configuration may add exclusions. Removing a default exclusion requires an explicit override, and the override is logged.

## 4. Approval and patch integrity (ADR-004)

Patch application is never triggered by a model message, an MCP call, a host instruction or a skill.

### 4.1 Risk classes for changed files

- **R0:** ordinary source and documentation.
- **R1:** data and configuration that change behaviour (for example JSON, YAML, TOML, INI and `.editorconfig`).
- **R2:** files that run code, or change how code runs later: CI workflows and anything under `.github/`, package scripts, build backends and entry points, task runners (for example `.vscode/tasks.json` and `Makefile`), Git hooks and attributes, shell and PowerShell scripts, and container files.
- **R3 (forbidden):** `.git/**`; paths outside the allowlist; secrets; binaries unless explicitly allowed; and any file matching an exclusion.

The approval view highlights R1 and R2 files. A proposal that contains an R3 file is rejected when it is generated.

### 4.2 Approval record (every field required)

- Task ID, approval ID and nonce.
- Workspace ID and canonical workspace root, or its hash.
- SHA-256 of the exact unified diff.
- Exact allowlisted file paths, each with its risk class.
- Preimage SHA-256 of each target file at proposal time.
- Operator session identifier from the local app.
- Status: PENDING, APPROVED, REJECTED, EXPIRED, CONSUMED or INVALIDATED.
- Created, approved, expiry and consumed timestamps.

### 4.3 Approval procedure

1. `lab review <task-id>` shows the task, the model, the routing reason, the risk classes, the affected files, a bounded unified diff, the patch SHA-256 and the preimage hashes.
2. `lab approve <task-id> --patch-sha256 <hash>` succeeds only if the hash matches the current proposal, the record is PENDING, and the user types the confirmation phrase that the command displays. Non-interactive approval is refused.
3. Expiry defaults to 30 minutes and is configurable from 5 to 60 minutes. Expired approvals are never used.
4. Approval is single-use and is consumed on successful application.
5. `lab reject <task-id>` rejects a proposal.

### 4.4 Apply procedure

1. Revalidate the workspace registration.
2. Recompute the patch hash. Reject on mismatch.
3. Recheck every target path (ADR-007) and every preimage hash. Reject on any difference.
4. Reject expired, consumed or invalidated approvals, and reject replayed nonces.
5. Apply only the exact approved patch to the exact approved files. Write atomically per file, with a backup.
6. Record the outcome, the backup location and the recovery procedure.
7. If anything differs from the approved state, a new review and approval are required.

### 4.5 Residual risk

A process running as the same OS user can run the CLI or modify the database. This is accepted for MVP and documented in ARCHITECTURE §16. The controls are: no MCP path, interactive confirmation, expiry, single use and audit records.

## 5. Tool permissions

- Each tool declares its permissions (ARCHITECTURE §6.1).
- MVP exposes no generic shell, process or test execution (ADR-003).
- Tool names and schemas are not a security boundary. Every handler authorizes every call.
- A tool that is not listed in PRD §8 is not exposed.

## 6. Web safety and SSRF controls (ADR-010)

For every URL fetch:

- Allow only `http` and `https`.
- Reject URLs that contain credentials. Allow only ports 80 and 443, unless the user configures a specific trusted endpoint.
- Resolve the host. Every resolved address must be public. Block loopback, private (RFC 1918 and equivalents), link-local, multicast, reserved, unspecified, carrier-grade NAT, IPv6 unique-local and link-local, and cloud metadata addresses. Evaluate IPv4-mapped IPv6 addresses against the IPv4 rules.
- Block local names: `localhost`, names ending in `.localhost`, single-label names, and any name that resolves to a private address.
- Connect to the validated address (pin the connection). Re-resolve and re-validate at every redirect. Allow at most 3 redirects.
- Enforce connect and total timeouts, response size, decompressed size and ratio, and content types (HTML and plain text only in MVP).
- Do not run scripts, download binaries or render active content. Send no cookies. Use a fixed user agent and a modest request rate.
- The search endpoint is a configured, trusted endpoint. Its default is loopback or private. A public endpoint requires explicit opt-in, HTTPS and a visible warning. Its credentials are never stored in the URL.

Search results and page contents are untrusted. Prompt injection must not change tool permissions, policy or approval state.

## 7. MCP security

- STDIO transport only. stdout is reserved for protocol messages.
- Strict input schemas with size limits. Unknown fields are rejected.
- Authorization on every handler call.
- No approve, reject, apply, shell, process, test, model-mutation, workspace-registration or configuration tools (ADR-002).
- No arbitrary filesystem reads. Every read goes through the workspace service.
- No remote MCP server unless the user configures and allowlists it (post-MVP).
- Host-facing responses follow the egress policy (§12).

## 8. Skills and plugins

- Skills are untrusted prompt content. Validate folder names, metadata, file sizes and relative references.
- Skill scripts never run automatically.
- Sidecar permissions are requests. The central policy decides grants.
- MVP runs no third-party plugin code and has no plugin runner.
- A future plugin runner must not claim isolation merely because it uses a subprocess or a venv. It needs OS-level containment, tests, process-tree termination, environment isolation and network disabled by default.

## 9. Local services and exposure

- Ollama and llama-server default to loopback.
- The MCP surface uses STDIO and opens no port.
- Any future local control API binds to loopback, requires a per-session token, validates the `Host` and `Origin` headers and does not enable CORS.
- Non-loopback endpoints are refused by default. They can be enabled explicitly. Each enablement is shown by `lab doctor` and logged.
- Never bind to `0.0.0.0` by default.

## 10. Logging, retention and privacy

- No telemetry. No automatic uploads.
- Never log secrets, credentials, full source files or unredacted prompt payloads.
- Log tool name, task ID, timing, status, egress mode, response size and bounded diagnostics.
- Retention defaults: staging artifacts 7 days (D9); task history and logs 90 days (D10). Both are configurable. A clear-history command exists.
- Task history is local and may contain user-authored text. The user guide must say so.
- Backups and exports apply exclusions and redaction.

## 11. Git invocation (ADR-006)

Git is optional and disabled by default in MVP. When it is enabled:

- Invoke Git with argument arrays, never through a shell.
- Scrub the environment: `GIT_CONFIG_NOSYSTEM=1`; `GIT_CONFIG_GLOBAL` pointing to an empty file that LAB creates (verify on Windows); `GIT_TERMINAL_PROMPT=0`.
- Pass `-c core.fsmonitor=false`, `--no-ext-diff`, `--no-textconv` and `--no-optional-locks`.
- Refuse repositories owned by another user. Never set `safe.directory` to a wildcard.
- LAB generates its own unified diffs. Proposals do not require Git.
- Each flag has a Windows test that uses a harmless marker file.

## 12. Egress policy (ADR-005)

- Every host-facing response declares its egress mode: `metadata` (default), `summary` or `excerpts`.
- `metadata`: names, sizes, counts, hashes, timestamps, routing decisions and task status. No file content.
- `summary`: text generated by a local model from permitted content. Redacted and size-bounded. It is still derived content. It requires explicit per-workspace opt-in.
- `excerpts`: bounded raw text (default cap 4 KiB per response), redacted. It requires explicit per-workspace opt-in, which is off by default. It is never used for R3 files.
- Each response includes its provenance and egress mode. The audit log records size and field classes, not content.

## 13. Security test checklist

The names and locations of the tests are in TESTING §4. The checklist covers:

- Traversal: `..`, mixed separators, drive-relative paths, absolute paths in MCP input.
- Links: symbolic links, junctions, mount points and reparse points in any component.
- Hard links to excluded files, and link counts above one.
- UNC, device, reserved names and alternate data streams.
- 8.3 short names and case variants checked against exclusions.
- Exclusion of sensitive files, including all of `.git/**`.
- Size, total-byte, file-count and recursion limits.
- Hostnames that resolve to private addresses; redirects to private addresses; DNS rebinding.
- Malicious instructions in source files, logs, documentation and web content.
- Invalid, expired, consumed, replayed and hash-mismatched approvals.
- A target that changed after review (preimage mismatch).
- Patches that contain R2 and R3 files.
- Git configuration injection (fsmonitor, external diff, textconv) under the hardened invocation.
- MCP: invalid schemas, oversized arguments, authorization failures and the absence of forbidden tools.
- Egress: default `metadata`; no content leakage in host responses.
- The Ollama runtime adapter cannot call pull, create, copy, push or delete.

## 14. Residual risks

These are stated in ARCHITECTURE §16. Security documentation must not claim that these risks are absent.

## 15. Windows notes

Windows is the primary platform. Path semantics, reparse points, ACLs and reserved names are handled as described in §3. Security claims are made only after the Windows tests have run.
