"""Command-line entry point for LocalAgentBridge."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from localagentbridge import __version__
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.vault_service import VaultService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.config.settings import default_config
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.errors import LABError
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.infrastructure.logging.setup import configure_logging
from localagentbridge.infrastructure.monitoring.resources import collect_resource_snapshot
from localagentbridge.infrastructure.obsidian.vault_reader import LocalObsidianVaultReader
from localagentbridge.infrastructure.persistence.sqlite import SqliteTaskRepository
from localagentbridge.infrastructure.providers.ollama import OllamaProvider
from localagentbridge.mcp.handlers import McpToolDispatcher
from localagentbridge.mcp.server import McpStdioServer


def default_db_path() -> Path:
    """Resolve non-roaming local database path (ARCHITECTURE §11)."""
    env_override = os.environ.get("LAB_DB_PATH")
    if env_override:
        return Path(env_override)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return base / "LocalAgentBridge" / "lab.db"


def _open_repo(db_path: Path | None) -> SqliteTaskRepository:
    target = db_path or default_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    return SqliteTaskRepository(target)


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
        "--db-path",
        type=Path,
        default=None,
        help="Override SQLite database path (default: %%LOCALAPPDATA%%\\LocalAgentBridge\\lab.db).",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("doctor", help="Inspect local environment, safe defaults, and providers.")

    models_parser = sub.add_parser("models", help="Inspect configured local models.")
    models_sub = models_parser.add_subparsers(dest="models_action")
    models_sub.add_parser("status", help="Show default provider and model configuration.")

    ws_parser = sub.add_parser("workspace", help="Manage registered workspaces.")
    ws_sub = ws_parser.add_subparsers(dest="workspace_action")
    ws_sub.add_parser("defaults", help="Show workspace safety defaults.")
    ws_sub.add_parser("list", help="List registered workspaces.")
    ws_reg = ws_sub.add_parser("register", help="Register a workspace (read-only by default).")
    ws_reg.add_argument("workspace_id")
    ws_reg.add_argument("root_path")
    ws_reg.add_argument("--egress", choices=("metadata", "summary", "excerpts"), default="metadata")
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
    v_search = vault_sub.add_parser("search", help="Search notes inside a registered vault.")
    v_search.add_argument("vault_id")
    v_search.add_argument("query")

    hist = sub.add_parser("history", help="List recent task records from SQLite.")
    hist.add_argument("--limit", type=int, default=20)
    search_cmd = sub.add_parser("search", help="Search task history via SQLite FTS5.")
    search_cmd.add_argument("query")
    sub.add_parser("clear-history", help="Delete all persisted task records.")

    sub.add_parser("mcp-serve", help="Run the canonical 9-tool MCP STDIO server (ADR-002).")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = default_config()

    if args.command == "doctor":
        resources = collect_resource_snapshot()
        ollama_health = OllamaProvider(cfg.ollama_base_url, timeout_seconds=1.5).health()
        report = {
            "version": __version__,
            "python": sys.version.split()[0],
            "provider": cfg.provider,
            "ollama_base_url": cfg.ollama_base_url,
            "ollama_status": ollama_health.status.value,
            "workspace_read_only": cfg.workspace_read_only,
            "egress_mode": cfg.egress_mode,
            "git_enabled": cfg.git_enabled,
            "web_search_enabled": cfg.web_search_enabled,
            "ram_free_mb": resources.ram_free_mb,
            "vram_free_mb": resources.vram_free_mb,
        }
        print(json.dumps(report, indent=2))
        return 0

    if args.command == "models":
        print(json.dumps({"provider": cfg.provider, "ollama_base_url": cfg.ollama_base_url}))
        return 0

    if args.command == "workspace":
        return _handle_workspace(args, cfg.workspace_read_only, cfg.egress_mode)

    if args.command == "vault":
        return _handle_vault(args)

    if args.command in {"history", "search", "clear-history"}:
        return _handle_history(args)

    if args.command == "mcp-serve":
        configure_logging(cfg.logging_level)
        repo = _open_repo(args.db_path)
        try:
            ws_service = WorkspaceService(LocalWorkspaceReader())
            for ws in repo.list_workspaces(kind="workspace"):
                ws_service.register(
                    ws.workspace_id,
                    ws.root_path,
                    read_only=ws.read_only,
                    egress_mode=ws.egress_mode,
                    allow_hardlinks=ws.allow_hardlinks,
                )
            dispatcher = McpToolDispatcher(
                workspace_service=ws_service,
                task_service=TaskService(repository=repo),
                searxng_configured=cfg.web_search_enabled,
            )
            McpStdioServer(dispatcher).serve()
            return 0
        finally:
            repo.close()

    return 0


def _handle_workspace(
    args: argparse.Namespace,
    default_read_only: bool,
    default_egress: str,
) -> int:
    action = args.workspace_action
    if action == "defaults" or action is None:
        print(json.dumps({"read_only": default_read_only, "egress_mode": default_egress}))
        return 0

    repo = _open_repo(args.db_path)
    try:
        if action == "register":
            resolved = str(Path(args.root_path).resolve())
            record = WorkspaceRecord(
                workspace_id=str(args.workspace_id),
                root_path=resolved,
                read_only=True,
                egress_mode=str(args.egress),
            )
            repo.save_workspace(record, kind="workspace")
            print(json.dumps({"registered": record.workspace_id, "root_path": record.root_path}))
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
        print(json.dumps({"error": exc.code.value, "message": exc.message}))
        return 1
    finally:
        repo.close()
    return 0


def _handle_vault(args: argparse.Namespace) -> int:
    action = args.vault_action
    repo = _open_repo(args.db_path)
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

        if action == "list" or action is None:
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

        vault_svc = VaultService(LocalObsidianVaultReader())
        for v in repo.list_workspaces(kind="obsidian"):
            vault_svc.register_vault(v.workspace_id, v.root_path, egress_mode=v.egress_mode)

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
                )
            )
            return 0

        if action == "search":
            hits = vault_svc.search_vault(str(args.vault_id), str(args.query))
            print(
                json.dumps(
                    {
                        "vault_id": str(args.vault_id),
                        "query": str(args.query),
                        "results": [
                            {"relative_path": h.relative_path, "title": h.title} for h in hits
                        ],
                    },
                    indent=2,
                )
            )
            return 0
    except LABError as exc:
        print(json.dumps({"error": exc.code.value, "message": exc.message}))
        return 1
    finally:
        repo.close()
    return 0


def _handle_history(args: argparse.Namespace) -> int:
    repo = _open_repo(args.db_path)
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
    finally:
        repo.close()
    return 0
