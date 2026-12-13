"""Staged diff & patch inspection tool handler (Category: diff)."""

from __future__ import annotations

from typing import Any

from localagentbridge.domain.enums import ErrorCode, FileRiskClass
from localagentbridge.domain.errors import LABError
from localagentbridge.tools.categories import ToolContext


def compute_diff_stats(unified_diff: str, file_count: int) -> dict[str, int]:
    """Count added and removed lines in a unified diff."""
    added = 0
    removed = 0
    for line in unified_diff.splitlines():
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return {
        "files_changed": file_count,
        "lines_added": added,
        "lines_removed": removed,
    }


def handle_get_proposed_diff(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Return staged proposal metadata, diff stats, and egress-gated unified diff."""
    task_id = str(args["task_id"])
    found = ctx.task_service.get(task_id)
    if found is None:
        raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
    proposal = ctx.approval_service.find(task_id) if ctx.approval_service is not None else None
    if proposal is None:
        return ctx.egress_service.filter_metadata(
            {"task_id": found.task_id, "has_proposal": False},
            provenance="lab.get_proposed_diff",
        ).to_dict()

    ws, _ = ctx.resolve_workspace_or_vault(proposal.workspace_id)
    diff_meta: dict[str, Any] = {
        "task_id": proposal.task_id,
        "has_proposal": True,
        "approval_status": proposal.status.value,
        "patch_sha256": proposal.patch_sha256,
        "expires_at": proposal.expires_at,
        "diff_stats": compute_diff_stats(proposal.unified_diff, len(proposal.files)),
        "files": [
            {
                "relative_path": f.relative_path,
                "risk_class": f.risk_class.value,
            }
            for f in proposal.files
        ],
    }
    if ws.egress_mode == "excerpts":
        highest_risk = (
            FileRiskClass.R2
            if any(f.risk_class == FileRiskClass.R2 for f in proposal.files)
            else FileRiskClass.R0
        )
        return ctx.egress_service.filter_excerpt(
            ws,
            proposal.unified_diff,
            risk_class=highest_risk,
            metadata=diff_meta,
        ).to_dict()
    return ctx.egress_service.filter_metadata(
        diff_meta,
        provenance="lab.get_proposed_diff",
    ).to_dict()
