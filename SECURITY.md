# Security Model

Security is a product requirement. Default-deny decisions are enforced by ordinary application code, not entrusted to a language model.

## 1. Threat model

Assets to protect:

- User source code and project files.
- `.env`, API tokens, private keys, SSH material, browser profiles, credentials.
- Git history and uncommitted changes.
- User data and task history.
- Local services and other devices on the network.

Threat actors/input sources:

- Malicious or compromised project files.
- Prompt injection in source comments, logs, documentation, web pages, search snippets, skills, or plugin metadata.
- Malicious tool arguments produced by a model.
- Malicious or compromised third-party skill/plugin packages.
- SSRF attempts through arbitrary URLs.
- Accidental path traversal, symlinks, junctions, race conditions, and oversized inputs.
- Misconfigured local network listeners.

## 2. Security principles

1. Default deny.
2. Least privilege.
3. Read-only before write.
4. Explicit user approval for every write application.
5. Localhost-only service bindings by default.
6. Treat model output as untrusted.
7. Treat files, web pages, and skills as data/instructions from an untrusted source, never as authority.
8. Record security-relevant events without logging secrets or entire source files.

## 3. Workspace boundaries

- Require the user to register workspace roots.
- Canonicalize paths with Windows-aware handling.
- Resolve symlinks/junctions/reparse points before access and verify the final target remains inside the registered root.
- Reject UNC paths and device paths by default unless explicitly enabled by the user.
- Reject `..` traversal and alternate data stream syntax for MVP file operations.
- Apply exclusions before reading files.
- Bound file size, total bytes, file count, recursion depth, and text length.
- Avoid following symlinks during recursive listing by default.
- Revalidate the path immediately before opening and use safe file handling to reduce TOCTOU risk.

Default exclusions include `.env`, `.env.*`, private keys, certificate/private credential files, token files, common cloud credentials, browser profile folders, `.git` object internals, dependency caches, build outputs, and user-configured patterns. Exclusions are conservative and configurable; never weaken them automatically.

## 4. Approval and patch integrity

Patch application is never triggered by an LLM message or MCP tool call.

Approval record must bind:

- Task ID.
- Workspace ID and canonical workspace path.
- Patch content hash (SHA-256).
- Exact allowlisted file paths.
- Target file preimage hashes or equivalent state checks.
- Expiration timestamp.
- User identity/session within the local app.
- Approval state and timestamp.

At apply time:

1. Revalidate workspace registration.
2. Recompute patch hash.
3. Re-check target file hashes and paths.
4. Reject modified, expired, or replayed approvals.
5. Apply only the exact approved patch to the exact approved files.
6. Record outcome and rollback/recovery information.

If any relevant state differs, require a new review and approval.

## 5. Tool permissions

Each tool declares one or more permissions such as:

- `workspace.read`
- `workspace.propose_change`
- `workspace.apply_approved_change`
- `web.search`
- `web.fetch_public`
- `git.read`
- `process.run_allowlisted`

MVP never exposes generic shell execution. A specific approved test runner may be added later using command arrays, fixed executable paths, allowlisted arguments, timeouts, output caps, and environment allowlists.

## 6. Web safety / SSRF controls

For any URL fetch:

- Allow only `http` and `https` schemes.
- Reject credentials in URLs and nonstandard ports by default.
- Resolve hostnames and block loopback, private, link-local, multicast, reserved, and metadata-service addresses.
- Re-check every redirect target and DNS resolution.
- Block local hostnames, `.localhost`, and private network names by default.
- Apply response size, timeout, redirect, content-type, and decompression limits.
- Do not execute scripts, download binaries, or render active content.
- Use a fixed user agent and modest request rate.
- Respect site terms and robots policies where applicable.
- Search endpoint itself is an explicit trusted configuration exception; do not apply public-web restrictions to it, but ensure it is loopback/private only when intentionally configured by the user.

Search results and page contents are untrusted. Prompt injection must not change tool permissions, system policy, or approval state.

## 7. MCP security

- Use STDIO transport for local host integration.
- Keep stdout clean for protocol messages; logs go to stderr/files.
- Validate all tool input with strict schemas and size limits.
- Tool names and schemas are not a security boundary; handlers still authorize every call.
- Do not expose an approval tool.
- Do not expose local admin functions or arbitrary filesystem reads.
- Do not connect to a remote MCP server unless the user explicitly configured and allowlisted it.

## 8. Skills and plugins

Skills are untrusted prompt content. Validate folder names, metadata, file sizes, and relative references. Do not run skill scripts automatically. Sidecar permissions are requests only; the central permission policy decides actual grants.

MVP does not execute third-party plugin code. A future plugin runner must not claim strong isolation merely because it uses a subprocess or venv. It requires an explicit OS-level containment design, test coverage, process-tree termination, environment isolation, and disabled network by default.

## 9. Local service exposure

- Ollama default endpoint: loopback.
- llama-server default binding: loopback.
- LAB MCP: STDIO; no server port.
- SearXNG endpoint: user-configured; local self-hosting recommended.
- Desktop/local control interface: loopback only if a local HTTP control API is added.

Do not expose services on `0.0.0.0` by default. Warn when a configured endpoint is non-loopback.

## 10. Logging and privacy

- No telemetry.
- No automatic uploads.
- Do not log API keys, credentials, full source files, or unredacted prompt payloads by default.
- Log tool name, task ID, timing, status, and bounded diagnostic details.
- Provide log retention and clear-history controls.
- Task history is local and may still contain user-authored task text; document this clearly.

## 11. Security testing checklist

- Path traversal (`..`, mixed separators, drive-relative paths).
- Symlink/junction/reparse point escape.
- UNC/device/alternate data stream paths.
- Sensitive-file exclusion.
- Large file and recursive directory limits.
- Hostname resolving to private IP.
- Redirect to loopback/private IP.
- DNS rebinding mitigation tests.
- Malicious instructions in source files and web content.
- Invalid, expired, replayed, or hash-mismatched approvals.
- Patch target changed after review.
- Unexpected plugin executable and manifest path.
- MCP invalid schema, oversized arguments, and authorization failures.
