"""Typed configuration defaults and TOML loader for LocalAgentBridge (ARCHITECTURE §13)."""

from __future__ import annotations

import ipaddress
import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError

VALID_EGRESS_MODES = frozenset({"metadata", "summary", "excerpts"})


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Typed configuration shape matching ARCHITECTURE §13 safe defaults."""

    app_name: str = "LocalAgentBridge"
    provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    llamacpp_base_url: str | None = None
    default_model: str | None = None
    searxng_base_url: str | None = None
    allow_non_loopback: bool = False
    workspace_read_only: bool = True
    egress_mode: str = "metadata"
    approval_expiry_minutes: int = 30
    retention_staging_days: int = 7
    retention_history_days: int = 90
    max_file_bytes: int = 65536
    max_total_read_bytes: int = 2 * 1024 * 1024
    max_files: int = 500
    max_depth: int = 10
    git_enabled: bool = False
    web_search_enabled: bool = False
    test_execution_enabled: bool = False
    automatic_model_downloads: bool = False
    plugin_execution_enabled: bool = False
    logging_level: str = "INFO"


def default_config() -> AppConfig:
    """Return conservative defaults without reading or writing local files."""
    return AppConfig()


def default_config_path() -> Path:
    """Return non-secret configuration path (%APPDATA%\\LocalAgentBridge\\config.toml)."""
    override = os.environ.get("LAB_CONFIG_PATH")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return base / "LocalAgentBridge" / "config.toml"


def _validate_endpoint(url: str, *, allow_non_loopback: bool, name: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise LABError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Invalid URL for {name}: {url!r}",
        )
    if parsed.username is not None or parsed.password is not None:
        raise LABError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Credentials in {name} URL are forbidden.",
        )
    if not allow_non_loopback and not _is_loopback(parsed.hostname):
        raise LABError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Non-loopback {name} endpoint {parsed.hostname!r} refused (ADR-010).",
        )
    return url.strip().rstrip("/")


def _is_loopback(hostname: str) -> bool:
    if hostname in {"127.0.0.1", "::1"}:
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


def load_config(config_path: Path | None = None) -> AppConfig:
    """Load and validate config.toml; returns safe defaults if file does not exist."""
    path = config_path or default_config_path()
    if not path.exists():
        return default_config()

    raw = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    allow_non_loopback = bool(raw.get("allow_non_loopback", False))

    ollama_url = _validate_endpoint(
        str(raw.get("ollama_base_url", "http://127.0.0.1:11434")),
        allow_non_loopback=allow_non_loopback,
        name="ollama_base_url",
    )

    llamacpp_raw = raw.get("llamacpp_base_url")
    llamacpp_url = (
        _validate_endpoint(
            str(llamacpp_raw),
            allow_non_loopback=allow_non_loopback,
            name="llamacpp_base_url",
        )
        if llamacpp_raw
        else None
    )

    searxng_raw = raw.get("searxng_base_url")
    searxng_url: str | None = None
    if searxng_raw:
        parsed_sx = urlparse(str(searxng_raw).strip())
        if parsed_sx.username is not None or parsed_sx.password is not None:
            raise LABError(
                ErrorCode.ENDPOINT_REFUSED,
                "Credentials in searxng_base_url are forbidden (ADR-010).",
            )
        if parsed_sx.scheme not in {"http", "https"} or not parsed_sx.hostname:
            raise LABError(ErrorCode.ENDPOINT_REFUSED, "Invalid searxng_base_url.")
        is_local = _is_loopback(parsed_sx.hostname)
        if not is_local and not bool(raw.get("allow_public_searxng", False)):
            raise LABError(
                ErrorCode.ENDPOINT_REFUSED,
                "Public SearXNG endpoint requires allow_public_searxng = true and HTTPS.",
            )
        if not is_local and parsed_sx.scheme != "https":
            raise LABError(
                ErrorCode.ENDPOINT_REFUSED,
                "Public SearXNG endpoint must use HTTPS (ADR-010).",
            )
        searxng_url = str(searxng_raw).strip().rstrip("/")

    egress_mode = str(raw.get("egress_mode", "metadata"))
    if egress_mode not in VALID_EGRESS_MODES:
        raise LABError(
            ErrorCode.INVALID_RESPONSE,
            f"Unsupported egress_mode {egress_mode!r}.",
        )

    expiry = int(raw.get("approval_expiry_minutes", 30))
    expiry = max(5, min(60, expiry))

    default_model_raw = raw.get("default_model")
    default_model = str(default_model_raw) if default_model_raw else None

    return AppConfig(
        app_name=str(raw.get("app_name", "LocalAgentBridge")),
        provider=str(raw.get("provider", "ollama")),
        ollama_base_url=ollama_url,
        llamacpp_base_url=llamacpp_url,
        default_model=default_model,
        searxng_base_url=searxng_url,
        allow_non_loopback=allow_non_loopback,
        workspace_read_only=bool(raw.get("workspace_read_only", True)),
        egress_mode=egress_mode,
        approval_expiry_minutes=expiry,
        retention_staging_days=max(1, int(raw.get("retention_staging_days", 7))),
        retention_history_days=max(1, int(raw.get("retention_history_days", 90))),
        max_file_bytes=max(1024, int(raw.get("max_file_bytes", 65536))),
        max_total_read_bytes=max(4096, int(raw.get("max_total_read_bytes", 2 * 1024 * 1024))),
        max_files=max(1, int(raw.get("max_files", 500))),
        max_depth=max(1, int(raw.get("max_depth", 10))),
        git_enabled=bool(raw.get("git_enabled", False)),
        web_search_enabled=bool(raw.get("web_search_enabled", False)) and searxng_url is not None,
        test_execution_enabled=False,
        automatic_model_downloads=False,
        plugin_execution_enabled=False,
        logging_level=str(raw.get("logging_level", "INFO")),
    )
