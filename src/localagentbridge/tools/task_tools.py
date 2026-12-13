"""Task delegation and status/result tool handlers (Category: task)."""

from __future__ import annotations

from typing import Any

from localagentbridge.application.approval_service import parse_proposed_file_blocks
from localagentbridge.domain.enums import ErrorCode, TaskCategory
from localagentbridge.domain.errors import LABError
from localagentbridge.tools.categories import ToolContext


def handle_delegate_task(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Route and run a bounded local task on a workspace or Obsidian vault."""
    target_id = str(args["workspace_id"])
    ws, is_vault = ctx.resolve_workspace_or_vault(target_id)
    hint_raw = str(args.get("category_hint", TaskCategory.LOCAL_READ_ONLY.value))
    hint = (
        TaskCategory(hint_raw)
        if hint_raw in {c.value for c in TaskCategory}
        else TaskCategory.LOCAL_READ_ONLY
    )
    health = ctx.probe_provider_health()
    resources = ctx.resource_collector()

    vault_hits = (
        ctx.vault_service.search_vault(target_id, str(args["prompt"]), max_results=3)
        if is_vault and ctx.vault_service is not None
        else []
    )
    context_text: str | None = (
        "Matching vault notes: " + ", ".join(f"{h.title} ({h.relative_path})" for h in vault_hits)
        if vault_hits
        else None
    )

    task = ctx.task_service.execute_task(
        workspace=ws,
        prompt=str(args["prompt"]),
        provider_health=health,
        selected_model=str(args.get("model", ctx.default_model)),
        resources=resources,
        category_hint=hint,
        context_text=context_text,
    )
    proposal_staged = False
    proposal_error: str | None = None
    if (
        task.decision.category == TaskCategory.LOCAL_PROPOSE_CHANGE
        and task.result_text
        and ctx.approval_service is not None
        and not is_vault
    ):
        changes = parse_proposed_file_blocks(task.result_text)
        if changes:
            try:
                ctx.approval_service.propose(
                    task_id=task.task_id,
                    workspace=ws,
                    changes=changes,
                    operator_session_id="mcp-staged",
                )
                proposal_staged = True
            except LABError as exc:
                proposal_error = f"{exc.code.value}: {exc.message}"
    return ctx.egress_service.filter_metadata(
        {
            "task_id": task.task_id,
            "status": task.status.value,
            "category": task.decision.category.value,
            "reason_codes": list(task.decision.reason_codes),
            "proposal_staged": proposal_staged,
            "error_detail": proposal_error or task.error_detail,
        },
        provenance="lab.delegate_task",
    ).to_dict()


def handle_get_task_status(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Return task status and deterministic gate reason codes."""
    task_id = str(args["task_id"])
    found = ctx.task_service.get(task_id)
    if found is None:
        raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
    return ctx.egress_service.filter_metadata(
        {
            "task_id": found.task_id,
            "status": found.status.value,
            "category": found.decision.category.value,
            "reason_codes": list(found.decision.reason_codes),
            "error_detail": found.error_detail,
        },
        provenance="lab.get_task_status",
    ).to_dict()


def handle_get_task_result(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Return structured task result subject to workspace egress policy."""
    task_id = str(args["task_id"])
    found = ctx.task_service.get(task_id)
    if found is None:
        raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
    ws, _ = ctx.resolve_workspace_or_vault(found.workspace_id)
    result_meta: dict[str, Any] = {
        "task_id": found.task_id,
        "status": found.status.value,
        "category": found.decision.category.value,
        "error_detail": found.error_detail,
    }
    if found.result_text is not None and ws.egress_mode in {"summary", "excerpts"}:
        return ctx.egress_service.filter_summary(
            ws,
            found.result_text,
            metadata=result_meta,
        ).to_dict()
    result_meta["summary_redacted_by_egress"] = found.result_text is not None
    return ctx.egress_service.filter_metadata(
        result_meta,
        provenance="lab.get_task_result",
    ).to_dict()
