"""Domain entities for local model providers."""

from __future__ import annotations

from dataclasses import dataclass, field

from localagentbridge.domain.enums import ProviderKind, ProviderStatus


@dataclass(frozen=True, slots=True)
class ProviderHealth:
    """Health snapshot reported by a provider adapter."""

    provider: ProviderKind
    status: ProviderStatus
    endpoint: str | None
    version: str | None = None
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """Metadata about an available local model."""

    model_id: str
    provider: ProviderKind
    size_bytes: int | None = None
    digest: str | None = None


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """Single message in a chat completion request."""

    role: str
    content: str


@dataclass(frozen=True, slots=True)
class ChatOptions:
    """Bounded inference options."""

    model: str
    temperature: float = 0.0
    max_tokens: int | None = None
    timeout_seconds: float = 30.0


@dataclass(frozen=True, slots=True)
class ChatResult:
    """Structured result from a provider chat call."""

    model: str
    content: str
    provider: ProviderKind
    done: bool = True
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class CapabilityProfile:
    """Model capabilities verified by probe/test, never inferred from model name."""

    model_id: str
    provider: ProviderKind
    verified: bool = False
    supports_chat: bool = True
    supports_embeddings: bool = False
    supports_tool_calling: bool = False
    supports_structured_output: bool = False
    context_length: int | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)
