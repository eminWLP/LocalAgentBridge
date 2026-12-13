from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from localagentbridge.application.approval_service import ApprovalService
from localagentbridge.bootstrap import build_mcp_dispatcher
from localagentbridge.config.settings import AppConfig
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.infrastructure.persistence.sqlite import SqliteTaskRepository
from localagentbridge.infrastructure.providers.http_transport import HttpResponse
from localagentbridge.infrastructure.providers.ollama import OllamaProvider


class _MockOllamaTransport:
    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> HttpResponse:
        if url.endswith("/api/version"):
            return HttpResponse(200, json.dumps({"version": "0.5.4"}).encode("utf-8"))
        if url.endswith("/api/tags"):
            return HttpResponse(
                200,
                json.dumps({"models": [{"name": "qwen3:8b", "size": 4096}]}).encode("utf-8"),
            )
        if url.endswith("/api/chat"):
            return HttpResponse(
                200,
                json.dumps(
                    {
                        "model": "qwen3:8b",
                        "message": {"role": "assistant", "content": "Summary of vault note."},
                        "done": True,
                    }
                ).encode("utf-8"),
            )
        raise AssertionError(f"Unexpected Ollama call: {method} {url}")


def test_mcp_dispatcher_executes_local_model_and_reads_vault_and_proposals(
    tmp_path: Path,
) -> None:
    ws_dir = tmp_path / "repo"
    ws_dir.mkdir()
    (ws_dir / "main.py").write_text("print('v1')\n", encoding="utf-8")

    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    (vault_dir / "Bridge.md").write_text("See [[Design]] #lab\n", encoding="utf-8")

    repo = SqliteTaskRepository(tmp_path / "lab.db")
    ws = WorkspaceRecord(
        workspace_id="repo1",
        root_path=str(ws_dir),
        read_only=False,
        egress_mode="summary",
    )
    repo.save_workspace(ws, kind="workspace")
    repo.save_workspace(
        WorkspaceRecord(workspace_id="vault1", root_path=str(vault_dir), egress_mode="summary"),
        kind="obsidian",
    )

    approvals = ApprovalService(repository=repo)
    approvals.propose(task_id="t-prop", workspace=ws, changes=[("main.py", "print('v2')\n")])

    provider = OllamaProvider(transport=_MockOllamaTransport())
    dispatcher = build_mcp_dispatcher(AppConfig(default_model="qwen3:8b"), repo, provider=provider)

    status = dispatcher.call_tool("lab_system_status", {})
    assert status["payload"]["provider_status"] == "healthy"
    assert status["payload"]["provider_version"] == "0.5.4"

    models = dispatcher.call_tool("lab_list_models", {})
    assert models["payload"]["models"][0]["model_id"] == "qwen3:8b"

    vault_info = dispatcher.call_tool("lab_inspect_workspace", {"workspace_id": "vault1"})
    assert vault_info["payload"]["note_count"] == 1
    assert vault_info["payload"]["notes"][0]["wikilinks"] == ["Design"]

    delegated = dispatcher.call_tool(
        "lab_delegate_task",
        {"workspace_id": "vault1", "prompt": "Summarize Bridge"},
    )
    assert delegated["payload"]["status"] == "completed"
    task_id = delegated["payload"]["task_id"]

    res = dispatcher.call_tool("lab_get_task_result", {"task_id": task_id})
    assert res["egress_mode"] == "summary"
    assert res["payload"]["summary"] == "Summary of vault note."

    # Also test staged proposal diff metadata (summary workspace must not receive raw diff)
    from localagentbridge.application.routing import RoutingRequest, route_task
    from localagentbridge.domain.entities import ProviderHealth, ResourceSnapshot, TaskRecord
    from localagentbridge.domain.enums import ProviderKind, ProviderStatus, TaskStatus

    decision = route_task(
        RoutingRequest(
            prompt="propose",
            workspace=ws,
            provider_health=ProviderHealth(
                ProviderKind.OLLAMA, ProviderStatus.HEALTHY, "http://127.0.0.1:11434"
            ),
            selected_model="qwen3:8b",
            resources=ResourceSnapshot(ram_free_mb=4096),
        )
    )
    repo.save(
        TaskRecord(
            task_id="t-prop",
            workspace_id="repo1",
            prompt="propose",
            status=TaskStatus.COMPLETED,
            decision=decision,
            created_at="2026-12-13T05:00:00Z",
        )
    )
    diff_meta = dispatcher.call_tool("lab_get_proposed_diff", {"task_id": "t-prop"})
    assert diff_meta["egress_mode"] == "metadata"
    assert diff_meta["payload"]["has_proposal"] is True
    assert "unified_diff" not in diff_meta["payload"]
    repo.close()
