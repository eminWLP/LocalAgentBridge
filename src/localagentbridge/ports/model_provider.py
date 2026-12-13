"""ModelProvider port protocol (ARCHITECTURE §4)."""

from __future__ import annotations

from collections.abc import Sequence
from threading import Event
from typing import Protocol

from localagentbridge.domain.entities import (
    CapabilityProfile,
    ChatMessage,
    ChatOptions,
    ChatResult,
    ModelInfo,
    ProviderHealth,
)


class ModelProvider(Protocol):
    """Minimal contract implemented by local model provider adapters."""

    def health(self) -> ProviderHealth:
        """Return current provider health and version."""
        ...

    def list_models(self) -> list[ModelInfo]:
        """List locally available models."""
        ...

    def chat(
        self,
        messages: Sequence[ChatMessage],
        options: ChatOptions,
        cancel_event: Event | None = None,
    ) -> ChatResult:
        """Run a bounded chat completion."""
        ...

    def capabilities(self, model_id: str) -> CapabilityProfile:
        """Return capability profile from tested/probed data, never model name."""
        ...

    def close(self) -> None:
        """Release any held resources."""
        ...
