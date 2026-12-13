"""Default exclusion rules (SECURITY §3.1 and ADR-011)."""

from __future__ import annotations

import fnmatch
from pathlib import PurePosixPath

DEFAULT_EXCLUDED_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".git",
        ".obsidian",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "dist",
        "build",
    }
)

DEFAULT_EXCLUDED_FILE_PATTERNS: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.pfx",
    "*.p12",
    "*.kdbx",
    "*.crt",
    "*.cer",
    "*credentials*.json",
    "*secret*",
    "*.token",
)


def is_excluded_relative_path(
    relative_path: str,
    *,
    extra_patterns: tuple[str, ...] = (),
) -> bool:
    """Check exclusions case-insensitively on canonical relative path parts."""
    normalized = relative_path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    if not normalized:
        return False
    parts = [part.lower() for part in PurePosixPath(normalized).parts]

    for part in parts[:-1]:
        if part in DEFAULT_EXCLUDED_DIR_NAMES:
            return True

    leaf = parts[-1]
    if leaf in DEFAULT_EXCLUDED_DIR_NAMES:
        return True

    if leaf.startswith("id_") and not leaf.endswith(".pub"):
        return True

    for pattern in (*DEFAULT_EXCLUDED_FILE_PATTERNS, *(p.lower() for p in extra_patterns)):
        if fnmatch.fnmatch(leaf, pattern) or fnmatch.fnmatch(normalized.lower(), pattern):
            return True

    return False
