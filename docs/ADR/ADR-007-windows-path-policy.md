# ADR-007: Windows path and file identity policy

- **Status:** Proposed
- **Date:** 2026-12-10
- **Owner decision:** None required.

## Context

The archived security model covered junctions, symbolic links, UNC paths and alternate data streams. It did not cover hard links, 8.3 short names, case-insensitive exclusions or file identity. It also did not require the final path to be verified after the file is opened.

## Decision

- All path-safety decisions are made in one module, `infrastructure/filesystem/safe_paths.py`. File identity checks live in `infrastructure/filesystem/file_identity.py`.
- Apply the complete rule list in SECURITY §3. The main points are:
  - at the MCP boundary, paths are workspace-relative only;
  - reject `..`, drive-relative paths, UNC paths, device paths, alternate data streams, reserved device names (including superscript-digit forms of COM and LPT names), and names ending in a space or a dot;
  - reject reparse points at every path component;
  - reject reads of files whose hard-link count is above one, unless the workspace allows it;
  - use volume serial and file index for identity;
  - evaluate exclusions on canonical long names, case-insensitively;
  - verify the final path after opening.

## Consequences

No other module makes path-safety decisions. The path tests must run on Windows.

## Verification

The path and link tests listed in TESTING §4, run on Windows.
