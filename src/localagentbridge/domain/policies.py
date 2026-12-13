"""File risk classification policy (SECURITY §4.1)."""

from __future__ import annotations

from pathlib import PurePosixPath

from localagentbridge.domain.enums import FileRiskClass

_R1_EXTENSIONS = frozenset({".json", ".yaml", ".yml", ".toml", ".ini"})
_R1_NAMES = frozenset({".editorconfig"})
_R2_EXTENSIONS = frozenset({".ps1", ".bat", ".cmd", ".sh"})
_R2_NAMES = frozenset(
    {
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "package.json",
        "makefile",
        "dockerfile",
    }
)
_R3_DIR_PREFIXES = (".git/", ".obsidian/")
_R3_SECRET_NAMES = frozenset({".env"})


def classify_file_risk(relative_path: str, *, is_excluded: bool = False) -> FileRiskClass:
    """Classify a workspace-relative path into R0..R3 (SECURITY §4.1)."""
    normalized = relative_path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    lower = normalized.lower()
    name = PurePosixPath(lower).name
    suffix = PurePosixPath(lower).suffix

    if (
        is_excluded
        or lower.startswith(_R3_DIR_PREFIXES)
        or name in _R3_SECRET_NAMES
        or name.startswith(".env.")
        or suffix in {".pem", ".key", ".pfx", ".p12", ".kdbx"}
    ):
        return FileRiskClass.R3

    if (
        lower.startswith(".github/")
        or lower == ".vscode/tasks.json"
        or name in _R2_NAMES
        or name.startswith("docker-compose")
        or suffix in _R2_EXTENSIONS
    ):
        return FileRiskClass.R2

    if name in _R1_NAMES or suffix in _R1_EXTENSIONS:
        return FileRiskClass.R1

    return FileRiskClass.R0
