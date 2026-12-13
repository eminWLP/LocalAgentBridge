"""Agent Skills discovery (names/descriptions first; scripts stay inert)."""

from __future__ import annotations

from pathlib import Path

from localagentbridge.skills.parser import (
    SkillSummary,
    parse_labbridge_sidecar,
    parse_skill_frontmatter,
)


def discover_skills(skills_root: Path) -> list[SkillSummary]:
    """Discover skills under *skills_root* without loading full bodies or running scripts."""
    if not skills_root.exists() or not skills_root.is_dir():
        return []

    found: list[SkillSummary] = []
    for entry in sorted(skills_root.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.is_symlink():
            continue
        skill_md = entry / "SKILL.md"
        if not skill_md.exists() or skill_md.is_symlink():
            continue
        name, description = parse_skill_frontmatter(skill_md)
        scripts_dir = entry / "scripts"
        has_scripts = scripts_dir.exists() and scripts_dir.is_dir()
        requested = parse_labbridge_sidecar(entry / "labbridge.toml")
        found.append(
            SkillSummary(
                name=name,
                description=description,
                skill_dir=entry,
                has_scripts=has_scripts,
                requested_permissions=requested,
            )
        )
    return found
