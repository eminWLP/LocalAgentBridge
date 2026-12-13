"""Safe, dependency-free configuration defaults for LocalAgentBridge."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Typed configuration shape matching ARCHITECTURE §13 safe defaults."""

    app_name: str = "LocalAgentBridge"
    provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    llamacpp_base_url: str | None = None
    default_model: str | None = None
    searxng_base_url: str | None = None
    workspace_read_only: bool = True
    egress_mode: str = "metadata"
    git_enabled: bool = False
    web_search_enabled: bool = False
    test_execution_enabled: bool = False
    automatic_model_downloads: bool = False
    plugin_execution_enabled: bool = False
    logging_level: str = "INFO"


def default_config() -> AppConfig:
    """Return conservative defaults without reading or writing local files."""
    return AppConfig()
