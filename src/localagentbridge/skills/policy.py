"""Skill security policy: skills never grant permissions; scripts stay inert."""

from __future__ import annotations

from localagentbridge.domain.enums import ErrorCode, Permission
from localagentbridge.domain.errors import PolicyViolationError
from localagentbridge.skills.parser import SkillSummary


def evaluate_skill_permissions(
    skill: SkillSummary,
    *,
    granted_permissions: frozenset[Permission],
) -> tuple[str, ...]:
    """Return only permissions already granted centrally; skills never grant authority."""
    granted_names = {p.value for p in granted_permissions}
    return tuple(p for p in skill.requested_permissions if p in granted_names)


def assert_skill_scripts_inert(skill: SkillSummary) -> None:
    """In MVP, skill scripts are never executed."""
    if skill.has_scripts:
        raise PolicyViolationError(
            ErrorCode.PERMISSION_DENIED,
            f"Skill {skill.name!r} contains scripts/, which remain inert in MVP.",
        )
