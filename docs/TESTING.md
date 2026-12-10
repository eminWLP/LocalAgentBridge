# Testing Strategy: LocalAgentBridge

**Version:** 0.3.0-draft · **Date:** 2026-12-10

No feature is complete because it worked once on a developer's machine. Claims are made only for tests that were executed. Every test report includes the exact commands, the counts and the environment.

## 1. Tools

- pytest for all tests.
- Ruff for linting and formatting.
- A static type checker, chosen in Sprint 0 and recorded in `docs/DEVELOPMENT.md`.
- A build check: build the wheel and the sdist, then install them into a clean virtual environment.

## 2. Test layout

```text
tests/
  unit/           routing gates, permissions, approval state machine, hashing,
                  path normalization, exclusions, redaction, schemas
  integration/    provider adapters against mocks; SQLite; MCP STDIO protocol;
                  hardened Git on Windows
  security/       adversarial tests listed in §4. They must pass before any security claim.
  e2e/            scripted scenarios with mocks; manual Windows scenarios documented separately
  windows/        tests that run on Windows only (marked)
```

Import-rule tests check the directions in ARCHITECTURE §3.

## 3. Environments

- **CI (deterministic):** a Windows runner for path, link, Git and MCP tests. No network access except package installation. No model downloads. No Ollama, SearXNG, GPU or Qdrant.
- **Local, opt-in:** Ollama integration, llama-server integration and SearXNG integration. These are enabled with markers and environment variables, and never run in CI by default.
- **Manual:** Antigravity and Codex host verification, using documented steps and recording the host versions used.

## 4. Required security tests

Each name below must exist in the test suite before its feature can be marked Tested.

**Paths and workspaces (ADR-007)**

- `test_traversal_dotdot_denied`
- `test_absolute_path_denied_in_mcp_input`
- `test_drive_relative_path_denied`
- `test_unc_path_denied_by_default`
- `test_device_path_denied`
- `test_reserved_device_name_denied`
- `test_alternate_data_stream_denied`
- `test_symlink_escape_denied`
- `test_junction_escape_denied`
- `test_reparse_point_in_component_denied`
- `test_hardlink_to_excluded_file_denied`
- `test_hardlink_count_above_one_denied_by_default`
- `test_short_name_excluded_case_insensitive`
- `test_recursive_listing_does_not_follow_links`
- `test_final_path_verified_after_open`
- `test_size_and_count_limits_enforced`

**Exclusions (SECURITY §3.1)**

- `test_env_files_excluded`
- `test_private_keys_excluded`
- `test_git_directory_excluded`

**Approval (ADR-004)**

- `test_approval_requires_matching_patch_hash`
- `test_approval_rejected_when_expired`
- `test_approval_single_use`
- `test_approval_replay_rejected`
- `test_preimage_change_invalidates_approval`
- `test_non_interactive_approval_refused`
- `test_r3_file_rejected_at_generation`
- `test_r2_file_flagged_in_review`

**MCP (ADR-002)**

- `test_mcp_tool_list_matches_canonical_set`
- `test_mcp_has_no_approval_apply_shell_test_or_model_mutation_tools`
- `test_mcp_rejects_unknown_fields`
- `test_mcp_rejects_oversized_arguments`
- `test_mcp_stdout_contains_only_protocol_messages`

**Egress (ADR-005)**

- `test_default_egress_is_metadata`
- `test_excerpts_require_workspace_opt_in`
- `test_excerpt_size_cap_enforced`
- `test_no_secret_patterns_in_host_responses`

**Git (ADR-006), on Windows, with harmless marker files**

- `test_git_fsmonitor_config_not_executed`
- `test_git_external_diff_not_executed`
- `test_git_textconv_not_executed`
- `test_git_not_used_when_disabled`
- `test_git_refuses_foreign_owned_repository`

**Web and SSRF (ADR-010)**

- `test_scheme_other_than_http_https_denied`
- `test_credentials_in_url_denied`
- `test_private_and_loopback_addresses_denied`
- `test_metadata_address_denied`
- `test_hostname_resolving_to_private_denied`
- `test_redirect_to_private_denied`
- `test_dns_rebinding_pinned_connection`
- `test_response_size_and_decompression_limits`
- `test_content_type_allowlist`

**Local endpoints (ADR-010)**

- `test_runtime_adapter_cannot_pull_create_copy_push_delete`
- `test_non_loopback_endpoint_refused_by_default`

**Prompt injection**

- `test_instructions_in_source_comments_are_data`
- `test_instructions_in_web_content_do_not_change_permissions`
- `test_skill_cannot_grant_permissions`

**Logs (ARCHITECTURE §15)**

- `test_logs_contain_no_secret_patterns`
- `test_logs_contain_no_file_contents`

## 5. Routing tests

- Table-driven golden tests. Each row gives an input task, a workspace policy and a resource state, and maps to one exact category and an exact list of reason codes.
- Every gate has at least one failing case.
- Unknown resource status always yields a non-local decision.

## 6. Documentation consistency check

Run it before every sprint exit and before every release. The check fails if:

- any `docs/` path referenced in AGENTS.md or README.md does not exist;
- any `ADR-NNN` reference has no matching file in `docs/ADR/`;
- any non-archived document uses a retired name listed in ADR-001 or ADR-002, except in the CHANGELOG;
- two documents give different values for the same canonical item: MCP tool list, category enum, default endpoint, Python version or supported OS.

Implement it as a small script in Sprint 0. Until it exists, run the check manually and report it as manual.

## 7. Reporting

Each test report states:

- the command;
- the environment (Windows version, Python version, dependency versions);
- counts of passed, failed, skipped and errored tests;
- every test that was not run, with the reason.

Skipped tests are never counted as passed.
