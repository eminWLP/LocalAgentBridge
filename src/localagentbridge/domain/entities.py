"""Domain entities for providers, workspaces, routing, and tasks."""

from __future__ import annotations

from dataclasses import dataclass, field

from localagentbridge.domain.enums import (
    ProviderKind,
    ProviderStatus,
    RiskLevel,
    TaskCategory,
    TaskStatus,
)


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
    timeout_seconds: float = 120.0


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


@dataclass(frozen=True, slots=True)
class WorkspaceRecord:
    """Registered local workspace (CLI-registered only)."""

    workspace_id: str
    root_path: str
    read_only: bool = True
    egress_mode: str = "metadata"
    allow_hardlinks: bool = False


@dataclass(frozen=True, slots=True)
class FileEntry:
    """Bounded workspace file metadata."""

    relative_path: str
    size_bytes: int
    sha256: str | None = None


@dataclass(frozen=True, slots=True)
class GateResult:
    """Result of a single deterministic routing gate."""

    gate: str
    passed: bool
    reason_code: str
    detail: str = ""


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    """Explainable routing outcome (ADR-001; no destination field)."""

    category: TaskCategory
    reason_codes: tuple[str, ...]
    gate_results: tuple[GateResult, ...]
    selected_provider: str | None
    selected_model: str | None
    context_budget_tokens: int
    risk_class: RiskLevel


@dataclass(frozen=True, slots=True)
class TaskRecord:
    """Tracked local task entity."""

    task_id: str
    workspace_id: str
    prompt: str
    status: TaskStatus
    decision: RoutingDecision
    created_at: str
    result_text: str | None = None
    error_detail: str | None = None


@dataclass(frozen=True, slots=True)
class ResourceSnapshot:
    """System resource snapshot; missing values are reported as 'unknown'."""

    ram_free_mb: int | str = "unknown"
    vram_free_mb: int | str = "unknown"
    timestamp_utc: str = ""

    def is_sufficient(self, min_ram_mb: int = 1024) -> bool:
        """Per ARCHITECTURE §14, 'unknown' counts as insufficient."""
        if not isinstance(self.ram_free_mb, int):
            return False
        return self.ram_free_mb >= min_ram_mb
