"""Safe, dependency-free configuration defaults for the initial package skeleton."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Minimal configuration shape; provider integrations arrive in Sprint 1."""

    app_name: str = "LocalAgentBridge"
    provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    workspace_read_only: bool = True
    web_search_enabled: bool = False
    automatic_model_downloads: bool = False
    plugin_execution_enabled: bool = False


def default_config() -> AppConfig:
    """Return conservative defaults without reading or writing local files."""

    return AppConfig()
