"""Composition root wiring infrastructure adapters into application services."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from localagentbridge.application.approval_service import ApprovalService
from localagentbridge.application.egress_service import EgressService
from localagentbridge.application.task_service import TaskService
from localagentbridge.application.vault_service import VaultService
from localagentbridge.application.workspace_service import WorkspaceService
from localagentbridge.config.settings import AppConfig, load_config
from localagentbridge.desktop.app import launch_desktop
from localagentbridge.desktop.presenter import DesktopPresenter
from localagentbridge.infrastructure.filesystem.safe_paths import validate_propose_target_path
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader
from localagentbridge.infrastructure.monitoring.resources import collect_resource_snapshot
from localagentbridge.infrastructure.obsidian.vault_index import ObsidianVaultIndex
from localagentbridge.infrastructure.obsidian.vault_reader import LocalObsidianVaultReader
from localagentbridge.infrastructure.persistence.sqlite import SqliteTaskRepository
from localagentbridge.infrastructure.providers.llamacpp import LlamaCppProvider
from localagentbridge.infrastructure.providers.ollama import OllamaProvider
from localagentbridge.infrastructure.search.searxng import SearxngClient
from localagentbridge.mcp.handlers import McpToolDispatcher
from localagentbridge.ports.model_provider import ModelProvider


def default_data_dir() -> Path:
    """Resolve non-roaming local data directory (ARCHITECTURE §11)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return base / "LocalAgentBridge"


def default_db_path() -> Path:
    """Resolve non-roaming local database path (ARCHITECTURE §11)."""
    env_override = os.environ.get("LAB_DB_PATH")
    if env_override:
        return Path(env_override)
    return default_data_dir() / "lab.db"


def default_staging_dir(db_path: Path | None = None) -> Path:
    """Resolve non-roaming staging directory alongside the active database."""
    if db_path is not None:
        return db_path.parent / "staging"
    return default_data_dir() / "staging"


def default_log_file(db_path: Path | None = None) -> Path:
    """Resolve rotating log file path."""
    if db_path is not None:
        return db_path.parent / "logs" / "lab.log"
    return default_data_dir() / "logs" / "lab.log"


def open_repository(db_path: Path | None = None) -> SqliteTaskRepository:
    """Open and migrate the SQLite repository."""
    target = db_path or default_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    return SqliteTaskRepository(target)


def build_approval_service(
    cfg: AppConfig,
    repo: SqliteTaskRepository,
    *,
    db_path: Path | None = None,
) -> ApprovalService:
    """Instantiate ApprovalService with ADR-007 path validation and local staging."""
    return ApprovalService(
        default_expiry_minutes=cfg.approval_expiry_minutes,
        repository=repo,
        path_validator=lambda root, rel, allow_hl: validate_propose_target_path(
            root,
            rel,
            allow_hardlinks=allow_hl,
        ),
        staging_dir=default_staging_dir(db_path),
    )


def build_provider(cfg: AppConfig) -> ModelProvider:
    """Instantiate the configured ModelProvider adapter."""
    if cfg.provider == "llamacpp":
        return LlamaCppProvider(
            cfg.llamacpp_base_url,
            allow_non_loopback=cfg.allow_non_loopback,
        )
    return OllamaProvider(
        cfg.ollama_base_url,
        allow_non_loopback=cfg.allow_non_loopback,
    )


def build_mcp_dispatcher(
    cfg: AppConfig,
    repo: SqliteTaskRepository,
    *,
    provider: ModelProvider | None = None,
    db_path: Path | None = None,
) -> McpToolDispatcher:
    """Wire real persistence, provider, resources, search, approvals, and Obsidian vaults."""
    ws_service = WorkspaceService(LocalWorkspaceReader())
    for ws in repo.list_workspaces(kind="workspace"):
        ws_service.register(
            ws.workspace_id,
            ws.root_path,
            read_only=ws.read_only,
            egress_mode=ws.egress_mode,
            allow_hardlinks=ws.allow_hardlinks,
        )

    vault_index = ObsidianVaultIndex(db_path or default_db_path())
    vault_service = VaultService(LocalObsidianVaultReader(), index=vault_index)
    for vault in repo.list_workspaces(kind="obsidian"):
        vault_service.register_vault(
            vault.workspace_id,
            vault.root_path,
            egress_mode=vault.egress_mode,
            allow_hardlinks=vault.allow_hardlinks,
        )

    active_provider = provider or build_provider(cfg)
    search_client = (
        SearxngClient(
            cfg.searxng_base_url,
            allow_non_loopback=True if cfg.searxng_base_url else False,
        )
        if cfg.web_search_enabled and cfg.searxng_base_url
        else SearxngClient(None)
    )
    approvals = build_approval_service(cfg, repo, db_path=db_path)
    tasks = TaskService(repository=repo, provider=active_provider)

    return McpToolDispatcher(
        workspace_service=ws_service,
        task_service=tasks,
        egress_service=EgressService(),
        provider=active_provider,
        resource_collector=collect_resource_snapshot,
        search_client=search_client,
        approval_service=approvals,
        vault_service=vault_service,
        searxng_configured=search_client.is_configured,
        default_model=cfg.default_model or "qwen3:8b",
    )


def build_desktop_presenter(
    cfg: AppConfig,
    repo: SqliteTaskRepository,
    *,
    provider: ModelProvider | None = None,
    db_path: Path | None = None,
) -> DesktopPresenter:
    """Wire DesktopPresenter with live persistence, provider, resources, and vaults."""
    ws_service = WorkspaceService(LocalWorkspaceReader())
    for ws in repo.list_workspaces(kind="workspace"):
        ws_service.register(
            ws.workspace_id,
            ws.root_path,
            read_only=ws.read_only,
            egress_mode=ws.egress_mode,
            allow_hardlinks=ws.allow_hardlinks,
        )

    vault_records = repo.list_workspaces(kind="obsidian")
    vault_index = ObsidianVaultIndex(db_path or default_db_path())
    vault_service = VaultService(LocalObsidianVaultReader(), index=vault_index)
    for vault in vault_records:
        vault_service.register_vault(
            vault.workspace_id,
            vault.root_path,
            egress_mode=vault.egress_mode,
            allow_hardlinks=vault.allow_hardlinks,
        )

    active_provider = provider or build_provider(cfg)
    approvals = build_approval_service(cfg, repo, db_path=db_path)
    tasks = TaskService(repository=repo, provider=active_provider)

    return DesktopPresenter(
        task_service=tasks,
        approval_service=approvals,
        task_repository=repo,
        workspace_service=ws_service,
        vault_service=vault_service,
        registered_vaults=vault_records,
        provider=active_provider,
        resource_collector=collect_resource_snapshot,
        config=cfg,
    )


def main_desktop(
    *,
    config_path: Path | None = None,
    db_path: Path | None = None,
) -> int:
    """GUI entry point (`lab-desktop` and `lab desktop`) wiring SQLite, provider, and Qt UI."""
    cfg = load_config(config_path)
    repo = open_repository(db_path)
    try:
        presenter = build_desktop_presenter(cfg, repo, db_path=db_path)
        return launch_desktop(presenter)
    finally:
        repo.close()
