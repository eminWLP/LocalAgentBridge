"""MCP tool handlers routed through EgressService and application services."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from localagentbridge import __version__
from localagentbridge.application.approval_service import (
    ApprovalService,
    parse_proposed_file_blocks,
)
from localagentbridge.application.egress_service import EgressService, redact_secrets
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.vault_service import VaultService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.domain.entities import (
    ChatMessage,
    ChatOptions,
    ProviderHealth,
    ResourceSnapshot,
    WorkspaceRecord,
)
from localagentbridge.domain.enums import (
    ErrorCode,
    FileRiskClass,
    ProviderKind,
    ProviderStatus,
    TaskCategory,
)
from localagentbridge.domain.errors import LABError, ProviderError
from localagentbridge.mcp.schemas import (
    CANONICAL_MCP_TOOLS,
    MCP_TOOL_SCHEMAS,
    validate_tool_arguments,
)
from localagentbridge.ports.model_provider import ModelProvider
from localagentbridge.ports.search import SearchPort


class McpToolDispatcher:
    """Executes canonical MCP tools with strict egress filtering and zero infrastructure imports."""

    def __init__(
        self,
        *,
        workspace_service: WorkspaceService,
        task_service: TaskService,
        egress_service: EgressService | None = None,
        provider: ModelProvider | None = None,
        resource_collector: Callable[[], ResourceSnapshot] | None = None,
        search_client: SearchPort | None = None,
        approval_service: ApprovalService | None = None,
        vault_service: VaultService | None = None,
        searxng_configured: bool = False,
        default_model: str = "qwen3:8b",
    ) -> None:
        self._ws = workspace_service
        self._tasks = task_service
        self._egress = egress_service or EgressService()
        self._provider = provider
        self._resource_collector = resource_collector or (
            lambda: ResourceSnapshot(ram_free_mb="unknown", vram_free_mb="unknown")
        )
        self._search = search_client
        self._approvals = approval_service
        self._vaults = vault_service
        self._searxng_configured = (
            search_client.is_configured if search_client is not None else searxng_configured
        )
        self._default_model = default_model

    def list_tools(self) -> list[dict[str, Any]]:
        """Return canonical MCP tools (lab_search_web only when SearXNG is configured)."""
        tools: list[dict[str, Any]] = []
        for name in CANONICAL_MCP_TOOLS:
            if name == "lab_search_web" and not self._searxng_configured:
                continue
            tools.append(MCP_TOOL_SCHEMAS[name].to_mcp_dict())
        return tools

    def _resolve_workspace_or_vault(self, target_id: str) -> tuple[WorkspaceRecord, bool]:
        """Return (record, is_obsidian_vault)."""
        try:
            return self._ws.get(target_id), False
        except LABError:
            if self._vaults is not None:
                return self._vaults.get_vault(target_id), True
            raise

    def _probe_provider_health(self) -> ProviderHealth:
        if self._provider is None:
            return ProviderHealth(
                provider=ProviderKind.OLLAMA,
                status=ProviderStatus.UNAVAILABLE,
                endpoint=None,
                detail="No model provider attached.",
            )
        return self._provider.health()

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate and dispatch a canonical MCP tool call."""
        started = time.monotonic()
        status = "ok"
        egress_mode = "metadata"
        try:
            response = self._dispatch_tool(name, arguments)
            egress_mode = str(response.get("egress_mode", "metadata"))
            return response
        except Exception:
            status = "error"
            raise
        finally:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            logging.getLogger("localagentbridge.audit").info(
                "mcp.tool=%s status=%s egress_mode=%s duration_ms=%d",
                name,
                status,
                egress_mode,
                elapsed_ms,
            )

    def _dispatch_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        args = validate_tool_arguments(name, arguments)

        if name == "lab_system_status":
            health = self._probe_provider_health()
            resources = self._resource_collector()
            return self._egress.filter_metadata(
                {
                    "version": __version__,
                    "default_provider": health.provider.value,
                    "provider_status": health.status.value,
                    "provider_version": health.version,
                    "ram_free_mb": resources.ram_free_mb,
                    "vram_free_mb": resources.vram_free_mb,
                    "searxng_configured": self._searxng_configured,
                },
                provenance="lab.system_status",
            ).to_dict()

        if name == "lab_list_models":
            models_payload: list[dict[str, Any]] = []
            status = "unavailable"
            if self._provider is not None:
                health = self._provider.health()
                status = health.status.value
                if health.status == ProviderStatus.HEALTHY:
                    try:
                        models_payload = [
                            {
                                "model_id": m.model_id,
                                "provider": m.provider.value,
                                "size_bytes": m.size_bytes,
                            }
                            for m in self._provider.list_models()
                        ]
                    except ProviderError:
                        status = ProviderStatus.DEGRADED.value
            return self._egress.filter_metadata(
                {
                    "provider_status": status,
                    "models": models_payload,
                    "default_model": self._default_model,
                },
                provenance="lab.list_models",
            ).to_dict()

        if name == "lab_inspect_workspace":
            target_id = str(args["workspace_id"])
            max_files = int(args.get("max_files", 200))
            _, is_vault = self._resolve_workspace_or_vault(target_id)
            if is_vault and self._vaults is not None:
                return self._vaults.inspect_vault_for_host(target_id, max_notes=max_files).to_dict()
            files = self._ws.inspect_files(target_id, max_files=max_files)
            return self._egress.filter_metadata(
                {
                    "workspace_id": target_id,
                    "file_count": len(files),
                    "files": [
                        {"relative_path": f.relative_path, "size_bytes": f.size_bytes}
                        for f in files
                    ],
                },
                provenance="lab.inspect_workspace",
            ).to_dict()

        if name == "lab_delegate_task":
            target_id = str(args["workspace_id"])
            ws, is_vault = self._resolve_workspace_or_vault(target_id)
            hint_raw = str(args.get("category_hint", TaskCategory.LOCAL_READ_ONLY.value))
            hint = (
                TaskCategory(hint_raw)
                if hint_raw in {c.value for c in TaskCategory}
                else TaskCategory.LOCAL_READ_ONLY
            )
            health = self._probe_provider_health()
            resources = self._resource_collector()

            vault_hits = (
                self._vaults.search_vault(target_id, str(args["prompt"]), max_results=3)
                if is_vault and self._vaults is not None
                else []
            )
            context_text: str | None = (
                "Matching vault notes: "
                + ", ".join(f"{h.title} ({h.relative_path})" for h in vault_hits)
                if vault_hits
                else None
            )

            task = self._tasks.execute_task(
                workspace=ws,
                prompt=str(args["prompt"]),
                provider_health=health,
                selected_model=str(args.get("model", self._default_model)),
                resources=resources,
                category_hint=hint,
                context_text=context_text,
            )
            proposal_staged = False
            proposal_error: str | None = None
            if (
                task.decision.category == TaskCategory.LOCAL_PROPOSE_CHANGE
                and task.result_text
                and self._approvals is not None
                and not is_vault
            ):
                changes = parse_proposed_file_blocks(task.result_text)
                if changes:
                    try:
                        self._approvals.propose(
                            task_id=task.task_id,
                            workspace=ws,
                            changes=changes,
                            operator_session_id="mcp-staged",
                        )
                        proposal_staged = True
                    except LABError as exc:
                        proposal_error = f"{exc.code.value}: {exc.message}"
            return self._egress.filter_metadata(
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

        if name == "lab_get_task_status":
            task_id = str(args["task_id"])
            found = self._tasks.get(task_id)
            if found is None:
                raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
            return self._egress.filter_metadata(
                {
                    "task_id": found.task_id,
                    "status": found.status.value,
                    "category": found.decision.category.value,
                    "reason_codes": list(found.decision.reason_codes),
                    "error_detail": found.error_detail,
                },
                provenance="lab.get_task_status",
            ).to_dict()

        if name == "lab_get_task_result":
            task_id = str(args["task_id"])
            found = self._tasks.get(task_id)
            if found is None:
                raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
            ws, _ = self._resolve_workspace_or_vault(found.workspace_id)
            result_meta: dict[str, Any] = {
                "task_id": found.task_id,
                "status": found.status.value,
                "category": found.decision.category.value,
                "error_detail": found.error_detail,
            }
            if found.result_text is not None and ws.egress_mode in {"summary", "excerpts"}:
                return self._egress.filter_summary(
                    ws,
                    found.result_text,
                    metadata=result_meta,
                ).to_dict()
            result_meta["summary_redacted_by_egress"] = found.result_text is not None
            return self._egress.filter_metadata(
                result_meta,
                provenance="lab.get_task_result",
            ).to_dict()

        if name == "lab_analyze_logs":
            ws_id = str(args["workspace_id"])
            rel = str(args["relative_path"])
            ws, is_vault = self._resolve_workspace_or_vault(ws_id)
            if is_vault and self._vaults is not None:
                text = self._vaults.read_note_text_bounded(ws_id, rel)
            else:
                text = self._ws.read_text(ws_id, rel)
            lines = text.splitlines()
            error_lines = sum(1 for ln in lines if "error" in ln.lower())
            log_meta: dict[str, Any] = {
                "workspace_id": ws.workspace_id,
                "relative_path": rel,
                "line_count": len(lines),
                "error_line_count": error_lines,
            }
            if (
                self._provider is not None
                and ws.egress_mode in {"summary", "excerpts"}
                and self._probe_provider_health().status == ProviderStatus.HEALTHY
            ):
                try:
                    snippet = redact_secrets(text)[:4000]
                    res = self._provider.chat(
                        [
                            ChatMessage(
                                role="user",
                                content=f"Summarize key errors in this log:\n{snippet}",
                            )
                        ],
                        ChatOptions(model=self._default_model, max_tokens=256),
                    )
                    return self._egress.filter_summary(ws, res.content, metadata=log_meta).to_dict()
                except ProviderError:
                    pass
            return self._egress.filter_metadata(
                log_meta,
                provenance="lab.analyze_logs",
            ).to_dict()

        if name == "lab_search_web":
            if not self._searxng_configured or self._search is None:
                raise LABError(ErrorCode.UNCONFIGURED, "SearXNG is not configured.")
            search_hits = self._search.search(str(args["query"]))
            return self._egress.filter_metadata(
                {
                    "query": str(args["query"]),
                    "result_count": len(search_hits),
                    "results": [
                        {
                            "title": redact_secrets(h.title),
                            "url": h.url,
                            "engine": h.engine,
                        }
                        for h in search_hits
                    ],
                },
                provenance="lab.search_web",
            ).to_dict()

        if name == "lab_get_proposed_diff":
            task_id = str(args["task_id"])
            found = self._tasks.get(task_id)
            if found is None:
                raise LABError(ErrorCode.NOT_FOUND, f"Task {task_id!r} not found.")
            proposal = self._approvals.find(task_id) if self._approvals is not None else None
            if proposal is None:
                return self._egress.filter_metadata(
                    {"task_id": found.task_id, "has_proposal": False},
                    provenance="lab.get_proposed_diff",
                ).to_dict()

            ws, _ = self._resolve_workspace_or_vault(proposal.workspace_id)
            diff_meta: dict[str, Any] = {
                "task_id": proposal.task_id,
                "has_proposal": True,
                "approval_status": proposal.status.value,
                "patch_sha256": proposal.patch_sha256,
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
                return self._egress.filter_excerpt(
                    ws,
                    proposal.unified_diff,
                    risk_class=highest_risk,
                    metadata=diff_meta,
                ).to_dict()
            return self._egress.filter_metadata(
                diff_meta,
                provenance="lab.get_proposed_diff",
            ).to_dict()

        raise LABError(ErrorCode.NOT_FOUND, f"Unhandled MCP tool: {name!r}")
