"""Skill manifest and SKILL.md frontmatter parser."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError

MAX_SKILL_FILE_BYTES = 64 * 1024


@dataclass(frozen=True, slots=True)
class SkillSummary:
    """Lightweight metadata discovered from SKILL.md frontmatter."""

    name: str
    description: str
    skill_dir: Path
    has_scripts: bool
    requested_permissions: tuple[str, ...] = ()


def parse_skill_frontmatter(skill_md_path: Path) -> tuple[str, str]:
    """Parse name and description from YAML-like frontmatter without executing anything."""
    raw = skill_md_path.read_bytes()
    if len(raw) > MAX_SKILL_FILE_BYTES:
        raise LABError(
            ErrorCode.LIMIT_EXCEEDED,
            f"SKILL.md exceeds {MAX_SKILL_FILE_BYTES} bytes.",
        )
    text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise LABError(ErrorCode.INVALID_RESPONSE, "SKILL.md missing YAML frontmatter '---'.")

    name = ""
    description = ""
    for line in lines[1:]:
        stripped = line.strip()
        if stripped == "---":
            break
        if ":" in stripped:
            key, value = stripped.split(":", 1)
            k = key.strip().lower()
            v = value.strip().strip("\"'")
            if k == "name":
                name = v
            elif k == "description":
                description = v

    if not name:
        raise LABError(ErrorCode.INVALID_RESPONSE, "SKILL.md frontmatter missing 'name'.")
    return name, description


def parse_labbridge_sidecar(toml_path: Path) -> tuple[str, ...]:
    """Read optional labbridge.toml requested permissions (advisory requests only)."""
    if not toml_path.exists():
        return ()
    raw = toml_path.read_bytes()
    if len(raw) > MAX_SKILL_FILE_BYTES:
        raise LABError(ErrorCode.LIMIT_EXCEEDED, "labbridge.toml exceeds size limit.")
    data = tomllib.loads(raw.decode("utf-8-sig"))
    perms = data.get("requested_permissions", [])
    if not isinstance(perms, list):
        return ()
    return tuple(str(p) for p in perms)
