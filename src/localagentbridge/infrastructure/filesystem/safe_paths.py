"""Authoritative Windows path-safety gate (ADR-007 & SECURITY §3)."""

from __future__ import annotations

import os
import re
from pathlib import Path

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import PathSafetyError
from localagentbridge.infrastructure.filesystem.file_identity import (
    get_canonical_long_path,
    get_file_identity,
    get_final_path_from_fd,
    get_handle_identity,
    is_reparse_point,
)
from localagentbridge.infrastructure.filesystem.ignore_rules import is_excluded_relative_path

_RESERVED_BASE_NAMES: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
        *(f"COM{sup}" for sup in ("¹", "²", "³")),
        *(f"LPT{sup}" for sup in ("¹", "²", "³")),
    }
)

_DRIVE_RELATIVE_RE = re.compile(r"^[A-Za-z]:(?![\\/])")
_DRIVE_ABS_RE = re.compile(r"^[A-Za-z]:[\\/]")


def validate_relative_path_syntax(raw_path: str) -> str:
    """Validate a workspace-relative path against ADR-007 / SECURITY §3 syntax rules."""
    if not raw_path or not raw_path.strip():
        raise PathSafetyError(ErrorCode.PATH_DENIED, "Path must not be empty.")

    if "\x00" in raw_path:
        raise PathSafetyError(ErrorCode.PATH_DENIED, "Null byte in path is forbidden.")

    if raw_path.startswith(("\\\\.\\", "\\\\?\\", "\\\\")):
        raise PathSafetyError(ErrorCode.PATH_DENIED, f"UNC or device path denied: {raw_path!r}")

    if _DRIVE_RELATIVE_RE.match(raw_path):
        raise PathSafetyError(ErrorCode.PATH_DENIED, f"Drive-relative path denied: {raw_path!r}")

    if _DRIVE_ABS_RE.match(raw_path) or raw_path.startswith(("/", "\\")):
        raise PathSafetyError(
            ErrorCode.PATH_DENIED,
            f"Absolute path denied at workspace boundary: {raw_path!r}",
        )

    parts = raw_path.replace("\\", "/").split("/")
    for part in parts:
        if part in {"", ".", ".."}:
            if part == "..":
                raise PathSafetyError(
                    ErrorCode.PATH_DENIED,
                    f"Path traversal '..' denied: {raw_path!r}",
                )
            continue

        if ":" in part:
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Alternate data stream syntax denied: {raw_path!r}",
            )

        if part.endswith((" ", ".")):
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Trailing space or dot in path component denied: {part!r}",
            )

        stem = part.split(".", 1)[0].upper()
        if stem in _RESERVED_BASE_NAMES:
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Windows reserved device name denied: {part!r}",
            )

    normalized = "/".join(p for p in parts if p not in {"", "."})
    if not normalized:
        raise PathSafetyError(ErrorCode.PATH_DENIED, "Path resolves to empty relative path.")
    return normalized


def _is_within_root(candidate: Path, root: Path) -> bool:
    cand_norm = os.path.normcase(str(candidate))
    root_norm = os.path.normcase(str(root))
    if cand_norm == root_norm:
        return True
    prefix = root_norm.rstrip("\\/") + os.sep
    return cand_norm.startswith(prefix)


def _ensure_no_reparse_points(root: Path, target: Path) -> None:
    if is_reparse_point(root):
        raise PathSafetyError(
            ErrorCode.PATH_DENIED,
            f"Workspace root is a reparse point/symlink: {root}",
        )
    rel = target.relative_to(root)
    current = root
    for part in rel.parts:
        current = current / part
        if is_reparse_point(current):
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Reparse point/symlink in path component denied: {current}",
            )


def validate_propose_target_path(
    workspace_root: Path,
    relative_path: str,
    *,
    allow_hardlinks: bool = False,
    extra_exclusions: tuple[str, ...] = (),
) -> tuple[Path, str]:
    """Validate a propose/apply target (may be new or existing) under ADR-007."""
    rel_clean = validate_relative_path_syntax(relative_path)
    canonical_root = get_canonical_long_path(workspace_root)
    candidate = get_canonical_long_path(canonical_root / rel_clean)

    if not _is_within_root(candidate, canonical_root):
        raise PathSafetyError(
            ErrorCode.PATH_DENIED,
            f"Resolved path escapes workspace root: {relative_path!r}",
        )

    canonical_rel = candidate.relative_to(canonical_root).as_posix()
    if is_excluded_relative_path(canonical_rel, extra_patterns=extra_exclusions):
        raise PathSafetyError(
            ErrorCode.EXCLUSION_DENIED,
            f"Path matches security exclusion rule: {canonical_rel!r}",
        )

    _ensure_no_reparse_points(canonical_root, candidate)

    if candidate.exists():
        if not candidate.is_file():
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Target path exists and is not a regular file: {canonical_rel!r}",
            )
        identity = get_file_identity(candidate)
        if not allow_hardlinks and identity.link_count > 1:
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Hard-link count {identity.link_count} > 1 denied for {canonical_rel!r}",
            )

    return candidate, canonical_rel


def resolve_safe_workspace_file(
    workspace_root: Path,
    relative_path: str,
    *,
    allow_hardlinks: bool = False,
    extra_exclusions: tuple[str, ...] = (),
) -> tuple[Path, str]:
    """Validate *relative_path* inside *workspace_root* and return (canonical_path, rel_str)."""
    rel_clean = validate_relative_path_syntax(relative_path)
    canonical_root = get_canonical_long_path(workspace_root)
    candidate = get_canonical_long_path(canonical_root / rel_clean)

    if not _is_within_root(candidate, canonical_root):
        raise PathSafetyError(
            ErrorCode.PATH_DENIED,
            f"Resolved path escapes workspace root: {relative_path!r}",
        )

    canonical_rel = candidate.relative_to(canonical_root).as_posix()
    if is_excluded_relative_path(canonical_rel, extra_patterns=extra_exclusions):
        raise PathSafetyError(
            ErrorCode.EXCLUSION_DENIED,
            f"Path matches security exclusion rule: {canonical_rel!r}",
        )

    _ensure_no_reparse_points(canonical_root, candidate)

    if not candidate.exists() or not candidate.is_file():
        raise PathSafetyError(ErrorCode.NOT_FOUND, f"File not found: {canonical_rel!r}")

    identity = get_file_identity(candidate)
    if not allow_hardlinks and identity.link_count > 1:
        raise PathSafetyError(
            ErrorCode.PATH_DENIED,
            f"Hard-link count {identity.link_count} > 1 denied for {canonical_rel!r}",
        )

    return candidate, canonical_rel


def read_safe_text_file(
    workspace_root: Path,
    relative_path: str,
    *,
    max_bytes: int = 65536,
    allow_hardlinks: bool = False,
    extra_exclusions: tuple[str, ...] = (),
) -> str:
    """Safely open, post-open verify (TOCTOU defense), and read bounded UTF-8 text."""
    canonical_root = get_canonical_long_path(workspace_root)
    candidate, canonical_rel = resolve_safe_workspace_file(
        canonical_root,
        relative_path,
        allow_hardlinks=allow_hardlinks,
        extra_exclusions=extra_exclusions,
    )

    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    fd = os.open(str(candidate), flags)
    try:
        handle_id = get_handle_identity(fd)
        if not allow_hardlinks and handle_id.link_count > 1:
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Hard-link count {handle_id.link_count} > 1 denied on open handle.",
            )

        final_path = get_canonical_long_path(get_final_path_from_fd(fd))
        if not _is_within_root(final_path, canonical_root):
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"Post-open final path escaped workspace root: {final_path}",
            )
        final_rel = final_path.relative_to(canonical_root).as_posix()
        if is_excluded_relative_path(final_rel, extra_patterns=extra_exclusions):
            raise PathSafetyError(
                ErrorCode.EXCLUSION_DENIED,
                f"Post-open path matched exclusion rule: {final_rel!r}",
            )

        raw = os.read(fd, max_bytes + 1)
        if len(raw) > max_bytes:
            raise PathSafetyError(
                ErrorCode.LIMIT_EXCEEDED,
                f"File {canonical_rel!r} exceeds {max_bytes} byte read limit.",
            )
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise PathSafetyError(
                ErrorCode.PATH_DENIED,
                f"File {canonical_rel!r} is not valid UTF-8 text.",
            ) from exc
    finally:
        os.close(fd)
