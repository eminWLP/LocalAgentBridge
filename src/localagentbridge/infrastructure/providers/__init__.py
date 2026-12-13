"""Model provider adapters."""

from localagentbridge.infrastructure.providers.llamacpp import LlamaCppProvider
from localagentbridge.infrastructure.providers.ollama import OllamaProvider

__all__ = ["LlamaCppProvider", "OllamaProvider"]
