"""Command-line entry point for LocalAgentBridge."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from localagentbridge import __version__
from localagentbridge.application.vault_service import VaultService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.bootstrap import (
    build_approval_service,
    build_mcp_dispatcher,
    build_provider,
    default_db_path,
    default_log_file,
    main_desktop,
    open_repository,
)
from localagentbridge.config.settings import AppConfig, load_config
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.infrastructure.logging.setup import configure_logging
from localagentbridge.infrastructure.monitoring.resources import collect_resource_snapshot
from localagentbridge.infrastructure.obsidian.vault_index import ObsidianVaultIndex
from localagentbridge.infrastructure.obsidian.vault_reader import LocalObsidianVaultReader
from localagentbridge.infrastructure.providers.ollama_cli import pull_ollama_model_cli
from localagentbridge.mcp.server import McpStdioServer


def build_parser() -> argparse.ArgumentParser:
    """Build the LAB CLI parser."""
    parser = argparse.ArgumentParser(
        prog="lab",
        description="Local-first bridge between coding agents and local AI tools.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Override config.toml path (default: %%APPDATA%%\\LocalAgentBridge\\config.toml).",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Override SQLite database path (default: %%LOCALAPPDATA%%\\LocalAgentBridge\\lab.db).",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("doctor", help="Inspect local environment, safe defaults, and providers.")

    models_parser = sub.add_parser("models", help="Inspect or pull local models.")
    models_sub = models_parser.add_subparsers(dest="models_action")
    models_sub.add_parser("status", help="Show default provider and model configuration.")
    models_sub.add_parser("list", help="List available models from the configured provider.")
    pull_cmd = models_sub.add_parser(
        "pull",
        help="Pull an Ollama model after explicit interactive confirmation (ADR-010).",
    )
    pull_cmd.add_argument("model_id")

    ws_parser = sub.add_parser("workspace", help="Manage registered workspaces.")
    ws_sub = ws_parser.add_subparsers(dest="workspace_action")
    ws_sub.add_parser("defaults", help="Show workspace safety defaults.")
    ws_sub.add_parser("list", help="List registered workspaces.")
    ws_reg = ws_sub.add_parser("register", help="Register a workspace (read-only by default).")
    ws_reg.add_argument("workspace_id")
    ws_reg.add_argument("root_path")
    ws_reg.add_argument("--egress", choices=("metadata", "summary", "excerpts"), default="metadata")
    ws_reg.add_argument(
        "--allow-propose",
        action="store_true",
        help="Allow staging LOCAL_PROPOSE_CHANGE patches (still requires approval).",
    )
    ws_insp = ws_sub.add_parser("inspect", help="Inspect bounded workspace file inventory.")
    ws_insp.add_argument("workspace_id")
    ws_insp.add_argument("--max-files", type=int, default=100)

    vault_parser = sub.add_parser("vault", help="Manage read-only Obsidian Vaults (ADR-011).")
    vault_sub = vault_parser.add_subparsers(dest="vault_action")
    vault_sub.add_parser("list", help="List registered Obsidian Vaults.")
    v_reg = vault_sub.add_parser("register", help="Register a local Obsidian Vault.")
    v_reg.add_argument("vault_id")
    v_reg.add_argument("root_path")
    v_reg.add_argument("--egress", choices=("metadata", "summary", "excerpts"), default="metadata")
    v_insp = vault_sub.add_parser("inspect", help="Inspect Obsidian Vault note metadata.")
    v_insp.add_argument("vault_id")
    v_index = vault_sub.add_parser("index", help="Index vault notes into SQLite FTS5.")
    v_index.add_argument("vault_id")
    v_search = vault_sub.add_parser("search", help="Search notes inside a registered vault.")
    v_search.add_argument("vault_id")
    v_search.add_argument("query")
    v_search.add_argument("--tag", default=None, help="Optional tag filter.")
    v_search.add_argument("--limit", type=int, default=10)
    v_graph = vault_sub.add_parser("graph", help="Inspect vault Knowledge Graph (backlinks/hubs).")
    v_graph.add_argument("vault_id")
    v_graph.add_argument("--note", default=None, help="Optional relative path to inspect.")
    v_ask = vault_sub.add_parser("ask", help="Ask a local model using Second Brain Graph-RAG.")
    v_ask.add_argument("vault_id")
    v_ask.add_argument("question")
    v_ask.add_argument("--model", default=None)

    cfg_parser = sub.add_parser("config", help="Validate and inspect configuration.")
    cfg_sub = cfg_parser.add_subparsers(dest="config_action")
    cfg_sub.add_parser("validate", help="Validate config.toml and print sanitized settings.")

    tools_parser = sub.add_parser("tools", help="Inspect registered tools by category.")
    tools_sub = tools_parser.add_subparsers(dest="tools_action")
    tools_list = tools_sub.add_parser("list", help="List registered tools grouped by category.")
    tools_list.add_argument("--category", default=None, help="Optional tool category filter.")

    host_parser = sub.add_parser("host", help="Configure Antigravity and Codex MCP hosts.")
    host_sub = host_parser.add_subparsers(dest="host_action")
    host_sub.add_parser("status", help="Inspect Antigravity and Codex registration status.")
    host_inst = host_sub.add_parser(
        "install", help="Register LocalAgentBridge in Antigravity and Codex."
    )
    host_inst.add_argument("--target", choices=("all", "antigravity", "codex"), default="all")
    host_inst.add_argument(
        "--no-skill",
        action="store_true",
        help="Skip installing the Antigravity efficiency SKILL.md.",
    )
    host_uninst = host_sub.add_parser(
        "uninstall", help="Remove LocalAgentBridge from Antigravity and Codex."
    )
    host_uninst.add_argument("--target", choices=("all", "antigravity", "codex"), default="all")

    review_cmd = sub.add_parser("review", help="Review a staged change proposal (ADR-004).")
    review_cmd.add_argument("task_id")

    approve_cmd = sub.add_parser("approve", help="Interactively approve a staged proposal.")
    approve_cmd.add_argument("task_id")
    approve_cmd.add_argument("--patch-sha256", required=True)

    reject_cmd = sub.add_parser("reject", help="Reject a staged proposal.")
    reject_cmd.add_argument("task_id")

    apply_cmd = sub.add_parser("apply", help="Atomically apply an approved proposal.")
    apply_cmd.add_argument("task_id")

    hist = sub.add_parser("history", help="List recent task records from SQLite.")
    hist.add_argument("--limit", type=int, default=20)
    search_cmd = sub.add_parser("search", help="Search task history via SQLite FTS5.")
    search_cmd.add_argument("query")
    sub.add_parser("clear-history", help="Delete all persisted task records.")

    prune_cmd = sub.add_parser("prune", help="Remove expired staging artifacts and old history.")
    prune_cmd.add_argument("--history-days", type=int, default=None)
    prune_cmd.add_argument("--staging-days", type=int, default=None)

    export_cmd = sub.add_parser("export", help="Export redacted metadata backup JSON.")
    export_cmd.add_argument("output_path", type=Path)

    sub.add_parser("mcp-serve", help="Run the canonical 9-tool MCP STDIO server (ADR-002).")
    sub.add_parser("desktop", help="Launch the PySide6 desktop application.")

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    input_fn: Callable[[str], str] = input,
) -> int:
    """Run the CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
    except LABError as exc:
        print(json.dumps({"error": exc.code.value, "message": exc.message}, ensure_ascii=False))
        return 1

    if args.command == "doctor":
        return _handle_doctor(cfg)

    if args.command == "models":
        return _handle_models(args, cfg, input_fn=input_fn)

    if args.command == "workspace":
        return _handle_workspace(args, cfg)

    if args.command == "vault":
        return _handle_vault(args, cfg)

    if args.command == "host":
        return _handle_host(args)

    if args.command == "tools":
        from localagentbridge.tools.categories import build_default_tool_registry

        registry = build_default_tool_registry()
        cat_filter = getattr(args, "category", None)
        specs = registry.list_by_category(cat_filter) if cat_filter else registry.list_all()
        print(
            json.dumps(
                {
                    "tool_count": len(specs),
                    "tools": [
                        {
                            "name": s.name,
                            "category": s.category,
                            "version": s.version,
                            "risk_level": s.risk_level.value,
                            "default_egress": s.default_egress,
                            "mcp_exposed": s.mcp_exposed,
                            "permissions": [p.value for p in s.required_permissions],
                        }
                        for s in specs
                    ],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "config":
        print(
            json.dumps(
                {
                    "valid": True,
                    "provider": cfg.provider,
                    "ollama_base_url": cfg.ollama_base_url,
                    "egress_mode": cfg.egress_mode,
                    "allow_non_loopback": cfg.allow_non_loopback,
                    "retention_staging_days": cfg.retention_staging_days,
                    "retention_history_days": cfg.retention_history_days,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.command in {"review", "approve", "reject", "apply"}:
        return _handle_approval(args, cfg, input_fn=input_fn)

    if args.command in {"history", "search", "clear-history", "prune", "export"}:
        return _handle_history(args, cfg)

    if args.command == "mcp-serve":
        configure_logging(cfg.logging_level, log_file=default_log_file(args.db_path))
        repo = open_repository(args.db_path)
        try:
            dispatcher = build_mcp_dispatcher(cfg, repo, db_path=args.db_path)
            McpStdioServer(dispatcher).serve()
            return 0
        finally:
            repo.close()

    if args.command == "desktop":
        return main_desktop(config_path=args.config, db_path=args.db_path)

    return 0


def _handle_host(args: argparse.Namespace) -> int:
    from localagentbridge.infrastructure.host_setup import (
        get_host_status,
        install_antigravity_mcp,
        install_antigravity_skill,
        install_codex_mcp,
        uninstall_host_configs,
    )

    action = getattr(args, "host_action", None)
    if action in (None, "status"):
        print(json.dumps(get_host_status(), indent=2, ensure_ascii=False))
        return 0

    target = str(getattr(args, "target", "all"))
    if action == "install":
        results: dict[str, object] = {}
        if target in {"all", "antigravity"}:
            results["antigravity"] = install_antigravity_mcp()
            if not getattr(args, "no_skill", False):
                results["antigravity_skill"] = install_antigravity_skill()
        if target in {"all", "codex"}:
            results["codex"] = install_codex_mcp()
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0

    if action == "uninstall":
        print(json.dumps(uninstall_host_configs(target=target), indent=2, ensure_ascii=False))
        return 0

    return 0


def _handle_doctor(cfg: AppConfig) -> int:
    resources = collect_resource_snapshot()
    provider = build_provider(cfg)
    try:
        health = provider.health()
    finally:
        provider.close()
    report = {
        "version": __version__,
        "python": sys.version.split()[0],
        "provider": cfg.provider,
        "ollama_base_url": cfg.ollama_base_url,
        "ollama_status": health.status.value,
        "provider_version": health.version,
        "allow_non_loopback": cfg.allow_non_loopback,
        "workspace_read_only": cfg.workspace_read_only,
        "egress_mode": cfg.egress_mode,
        "retention_staging_days": cfg.retention_staging_days,
        "retention_history_days": cfg.retention_history_days,
        "git_enabled": cfg.git_enabled,
        "web_search_enabled": cfg.web_search_enabled,
        "ram_free_mb": resources.ram_free_mb,
        "vram_free_mb": resources.vram_free_mb,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def _handle_models(
    args: argparse.Namespace,
    cfg: AppConfig,
    *,
    input_fn: Callable[[str], str],
) -> int:
    action = args.models_action
    if action in (None, "status"):
        print(
            json.dumps(
                {
                    "provider": cfg.provider,
                    "ollama_base_url": cfg.ollama_base_url,
                    "default_model": cfg.default_model,
                }
            )
        )
        return 0

    if action == "list":
        provider = build_provider(cfg)
        try:
            models = provider.list_models()
            print(
                json.dumps(
                    {
                        "provider": cfg.provider,
                        "models": [
                            {"model_id": m.model_id, "size_bytes": m.size_bytes} for m in models
                        ],
                    },
                    indent=2,
                )
            )
            return 0
        except LABError as exc:
            print(json.dumps({"error": exc.code.value, "message": exc.message}, ensure_ascii=False))
            return 1
        finally:
            provider.close()

    if action == "pull":
        if cfg.provider != "ollama":
            print(json.dumps({"error": "unsupported", "message": "Pull only supports Ollama."}))
            return 1
        answer = input_fn(f"Pull Ollama model '{args.model_id}' from registry? [y/N]: ")
        if answer.strip().lower() not in {"y", "yes"}:
            print(json.dumps({"cancelled": True, "model_id": args.model_id}))
            return 1
        try:
            res = pull_ollama_model_cli(
                cfg.ollama_base_url,
                str(args.model_id),
                allow_non_loopback=cfg.allow_non_loopback,
                confirmed=True,
            )
            print(json.dumps({"pulled": str(args.model_id), "response": res}))
            return 0
        except LABError as exc:
            print(json.dumps({"error": exc.code.value, "message": exc.message}, ensure_ascii=False))
            return 1
    return 0


def _handle_workspace(args: argparse.Namespace, cfg: AppConfig) -> int:
    action = args.workspace_action
    if action in (None, "defaults"):
        print(json.dumps({"read_only": cfg.workspace_read_only, "egress_mode": cfg.egress_mode}))
        return 0

    repo = open_repository(args.db_path)
    try:
        if action == "register":
            resolved = str(Path(args.root_path).resolve())
            record = WorkspaceRecord(
                workspace_id=str(args.workspace_id),
                root_path=resolved,
                read_only=not bool(args.allow_propose),
                egress_mode=str(args.egress),
            )
            repo.save_workspace(record, kind="workspace")
            print(
                json.dumps(
                    {
                        "registered": record.workspace_id,
                        "root_path": record.root_path,
                        "read_only": record.read_only,
                        "egress_mode": record.egress_mode,
                    }
                )
            )
            return 0

        if action == "list":
            items = [
                {
                    "workspace_id": w.workspace_id,
                    "root_path": w.root_path,
                    "read_only": w.read_only,
                    "egress_mode": w.egress_mode,
                }
                for w in repo.list_workspaces(kind="workspace")
            ]
            print(json.dumps({"workspaces": items}, indent=2))
            return 0

        if action == "inspect":
            ws = repo.get_workspace(str(args.workspace_id), kind="workspace")
            if ws is None:
                print(json.dumps({"error": f"Workspace {args.workspace_id!r} not found."}))
                return 1
            ws_svc = WorkspaceService(LocalWorkspaceReader())
            ws_svc.register(
                ws.workspace_id,
                ws.root_path,
                read_only=ws.read_only,
                egress_mode=ws.egress_mode,
            )
            files = ws_svc.inspect_files(ws.workspace_id, max_files=int(args.max_files))
            print(
                json.dumps(
                    {
                        "workspace_id": ws.workspace_id,
                        "file_count": len(files),
                        "files": [
                            {"relative_path": f.relative_path, "size_bytes": f.size_bytes}
                            for f in files
                        ],
                    },
                    indent=2,
                )
            )
            return 0
    except LABError as exc:
        print(json.dumps({"error": exc.code.value, "message": exc.message}, ensure_ascii=False))
        return 1
    finally:
        repo.close()
    return 0


def _handle_vault(args: argparse.Namespace, cfg: AppConfig | None = None) -> int:
    action = args.vault_action
    repo = open_repository(args.db_path)
    try:
        if action == "register":
            resolved = str(Path(args.root_path).resolve())
            record = WorkspaceRecord(
                workspace_id=str(args.vault_id),
                root_path=resolved,
                read_only=True,
                egress_mode=str(args.egress),
            )
            repo.save_workspace(record, kind="obsidian")
            print(
                json.dumps({"registered_vault": record.workspace_id, "root_path": record.root_path})
            )
            return 0

        if action in (None, "list"):
            items = [
                {
                    "vault_id": v.workspace_id,
                    "root_path": v.root_path,
                    "egress_mode": v.egress_mode,
                }
                for v in repo.list_workspaces(kind="obsidian")
            ]
            print(json.dumps({"vaults": items}, indent=2))
            return 0

        idx_path = args.db_path or default_db_path()
        idx = ObsidianVaultIndex(idx_path)
        vault_svc = VaultService(LocalObsidianVaultReader(), index=idx)
        for v in repo.list_workspaces(kind="obsidian"):
            vault_svc.register_vault(v.workspace_id, v.root_path, egress_mode=v.egress_mode)

        try:
            if action == "inspect":
                inv = vault_svc.inspect_vault(str(args.vault_id))
                print(
                    json.dumps(
                        {
                            "vault_id": inv.vault_id,
                            "note_count": inv.note_count,
                            "unique_tags": list(inv.unique_tags),
                            "notes": [
                                {
                                    "relative_path": n.relative_path,
                                    "title": n.title,
                                    "tags": list(n.tags),
                                    "wikilinks": list(n.wikilinks),
                                }
                                for n in inv.notes
                            ],
                        },
                        indent=2,
                        ensure_ascii=False,
                    )
                )
                return 0

            if action == "index":
                indexed, skipped = vault_svc.sync_index(str(args.vault_id))
                print(
                    json.dumps(
                        {
                            "indexed_vault": str(args.vault_id),
                            "notes_indexed": indexed,
                            "notes_skipped": skipped,
                        }
                    )
                )
                return 0

            if action == "search":
                hits = vault_svc.search_vault_rich(
                    str(args.vault_id),
                    str(args.query),
                    tag=getattr(args, "tag", None),
                    max_results=int(getattr(args, "limit", 10)),
                )
                print(
                    json.dumps(
                        {
                            "vault_id": str(args.vault_id),
                            "query": str(args.query),
                            "results": [
                                {
                                    "relative_path": h.note.relative_path,
                                    "title": h.note.title,
                                    "score": h.score,
                                    "tags": list(h.note.tags),
                                    "backlinks": list(h.backlinks),
                                    "matched_heading": h.matched_heading,
                                    "snippet": h.snippet,
                                }
                                for h in hits
                            ],
                        },
                        indent=2,
                        ensure_ascii=False,
                    )
                )
                return 0

            if action == "graph":
                graph = vault_svc.build_graph(str(args.vault_id))
                note_filter = getattr(args, "note", None)
                payload: dict[str, object] = {
                    "vault_id": graph.vault_id,
                    "note_count": graph.note_count,
                    "edge_count": graph.edge_count,
                    "hub_notes": [{"path": p, "backlinks": c} for p, c in graph.hub_notes],
                    "orphan_notes": list(graph.orphan_notes),
                    "tag_counts": graph.tag_counts,
                }
                if note_filter:
                    payload["note_backlinks"] = list(graph.backlinks.get(str(note_filter), ()))
                print(json.dumps(payload, indent=2, ensure_ascii=False))
                return 0

            if action == "ask":
                from localagentbridge.application.task_service import TaskService
                from localagentbridge.domain.enums import TaskCategory
                from localagentbridge.infrastructure.monitoring.resources import (
                    collect_resource_snapshot,
                )

                active_cfg = cfg or load_config(args.config)
                provider = build_provider(active_cfg)
                try:
                    vault_rec = vault_svc.get_vault(str(args.vault_id))
                    question = str(args.question)
                    context_text = vault_svc.build_task_context(vault_rec.workspace_id, question)
                    hits = vault_svc.search_vault_rich(
                        vault_rec.workspace_id, question, max_results=3
                    )
                    task_svc = TaskService(repository=repo, provider=provider)
                    task = task_svc.execute_task(
                        workspace=vault_rec,
                        prompt=question,
                        provider_health=provider.health(),
                        selected_model=getattr(args, "model", None)
                        or active_cfg.default_model
                        or "qwen3:8b",
                        resources=collect_resource_snapshot(),
                        category_hint=TaskCategory.LOCAL_READ_ONLY,
                        context_text=context_text,
                    )
                    print(
                        json.dumps(
                            {
                                "vault_id": vault_rec.workspace_id,
                                "task_id": task.task_id,
                                "status": task.status.value,
                                "sources": [h.note.relative_path for h in hits],
                                "answer": task.result_text,
                                "error_detail": task.error_detail,
                            },
                            indent=2,
                            ensure_ascii=False,
                        )
                    )
                    return 0 if task.error_detail is None else 1
                finally:
                    provider.close()
        finally:
            idx.close()
    except LABError as exc:
        print(json.dumps({"error": exc.code.value, "message": exc.message}, ensure_ascii=False))
        return 1
    finally:
        repo.close()
    return 0


def _handle_approval(
    args: argparse.Namespace,
    cfg: AppConfig,
    *,
    input_fn: Callable[[str], str],
) -> int:
    repo = open_repository(args.db_path)
    approvals = build_approval_service(cfg, repo, db_path=args.db_path)
    try:
        task_id = str(args.task_id)
        if args.command == "review":
            rec = approvals.get(task_id)
            print(
                json.dumps(
                    {
                        "task_id": rec.task_id,
                        "approval_id": rec.approval_id,
                        "status": rec.status.value,
                        "workspace_id": rec.workspace_id,
                        "patch_sha256": rec.patch_sha256,
                        "confirmation_phrase": rec.confirmation_phrase,
                        "expires_at": rec.expires_at.isoformat(),
                        "files": [
                            {
                                "relative_path": f.relative_path,
                                "risk_class": f.risk_class.value,
                                "preimage_sha256": f.preimage_sha256,
                            }
                            for f in rec.files
                        ],
                        "unified_diff": rec.unified_diff[:8192],
                    },
                    indent=2,
                )
            )
            return 0

        if args.command == "approve":
            rec = approvals.get(task_id)
            phrase = input_fn(f"Type confirmation phrase '{rec.confirmation_phrase}' to approve: ")
            approved = approvals.approve(
                task_id,
                patch_sha256=str(args.patch_sha256),
                confirmation_input=phrase,
            )
            print(json.dumps({"task_id": approved.task_id, "status": approved.status.value}))
            return 0

        if args.command == "reject":
            rejected = approvals.reject(task_id)
            print(json.dumps({"task_id": rejected.task_id, "status": rejected.status.value}))
            return 0

        if args.command == "apply":
            rec = approvals.get(task_id)
            ws = repo.get_workspace(rec.workspace_id)
            if ws is None:
                raise LABError(
                    ErrorCode.NOT_FOUND,
                    f"Workspace {rec.workspace_id!r} not found in repository.",
                )
            consumed, backups = approvals.apply_approved(task_id, workspace=ws)
            print(
                json.dumps(
                    {
                        "task_id": consumed.task_id,
                        "status": consumed.status.value,
                        "backups": [str(b) for b in backups],
                    },
                    indent=2,
                )
            )
            return 0
    except LABError as exc:
        print(json.dumps({"error": exc.code.value, "message": exc.message}, ensure_ascii=False))
        return 1
    finally:
        repo.close()
    return 0


def _handle_history(args: argparse.Namespace, cfg: AppConfig) -> int:
    repo = open_repository(args.db_path)
    try:
        if args.command == "history":
            tasks = repo.list_recent(limit=int(args.limit))
            print(
                json.dumps(
                    {
                        "tasks": [
                            {
                                "task_id": t.task_id,
                                "workspace_id": t.workspace_id,
                                "status": t.status.value,
                                "category": t.decision.category.value,
                                "error_detail": t.error_detail,
                            }
                            for t in tasks
                        ]
                    },
                    indent=2,
                )
            )
            return 0
        if args.command == "search":
            tasks = repo.search_fts(str(args.query))
            print(
                json.dumps(
                    {
                        "query": str(args.query),
                        "tasks": [{"task_id": t.task_id, "prompt": t.prompt} for t in tasks],
                    },
                    indent=2,
                )
            )
            return 0
        if args.command == "clear-history":
            deleted = repo.clear_history()
            print(json.dumps({"deleted_tasks": deleted}))
            return 0
        if args.command == "prune":
            h_days = (
                int(args.history_days)
                if args.history_days is not None
                else cfg.retention_history_days
            )
            s_days = (
                int(args.staging_days)
                if args.staging_days is not None
                else cfg.retention_staging_days
            )
            approvals = build_approval_service(cfg, repo, db_path=args.db_path)
            pruned = repo.prune_older_than(days=h_days)
            pruned["pruned_staging"] = approvals.prune_expired_staging(retention_days=s_days)
            print(json.dumps(pruned, indent=2))
            return 0
        if args.command == "export":
            out = repo.export_redacted(Path(args.output_path))
            print(json.dumps({"exported": str(out)}))
            return 0
    finally:
        repo.close()
    return 0
