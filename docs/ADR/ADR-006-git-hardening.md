# ADR-006: Git invocation hardening

- **Status:** Proposed
- **Date:** 2026-12-10
- **Owner decision:** D5 (Git off by default in MVP).

## Context

Git reads repository-level configuration. Settings such as `core.fsmonitor`, `diff.external` and `diff.<driver>.textconv` can name programs that Git runs during `status` and `diff`. A crafted `.git` directory inside a workspace could therefore cause code execution. In a sandbox test, these settings passed on the command line did run their programs, and the flags `core.fsmonitor=false`, `--no-ext-diff` and `--no-textconv` stopped that. The test environment does not load repository-level configuration, so that path is not yet tested.

## Decision

- Git is optional and disabled by default in MVP.
- When Git is enabled:
  - arguments are passed as arrays, never through a shell;
  - the environment is scrubbed: `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL` pointing to an empty file that LAB creates (verify the Windows behaviour), and `GIT_TERMINAL_PROMPT=0`;
  - the flags `-c core.fsmonitor=false`, `--no-ext-diff`, `--no-textconv` and `--no-optional-locks` are always passed;
  - repositories owned by another user are refused, and `safe.directory` is never set to a wildcard.
- LAB generates its own unified diffs with a standard-library routine. Proposals do not need Git.

## Consequences

The default build works without Git. Enabling Git requires the Windows tests below to pass first.

## Verification

On Windows, using harmless marker files:

- `test_git_fsmonitor_config_not_executed`
- `test_git_external_diff_not_executed`
- `test_git_textconv_not_executed`
- `test_git_refuses_foreign_owned_repository`
