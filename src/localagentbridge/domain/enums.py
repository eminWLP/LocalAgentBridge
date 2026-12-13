"""Canonical domain enumerations."""

from __future__ import annotations

from enum import StrEnum


class ProviderKind(StrEnum):
    """Supported local model provider kinds."""

    OLLAMA = "ollama"
    LLAMACPP = "llamacpp"


class ProviderStatus(StrEnum):
    """Health status of a configured provider."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class ErrorCode(StrEnum):
    """Structured error codes for provider, path, and policy failures."""

    ENDPOINT_REFUSED = "endpoint_refused"
    DISALLOWED_ENDPOINT = "disallowed_endpoint"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    CONNECTION_ERROR = "connection_error"
    HTTP_ERROR = "http_error"
    INVALID_RESPONSE = "invalid_response"
    UNCONFIGURED = "unconfigured"
    PATH_DENIED = "path_denied"
    EXCLUSION_DENIED = "exclusion_denied"
    LIMIT_EXCEEDED = "limit_exceeded"
    NOT_FOUND = "not_found"
    PERMISSION_DENIED = "permission_denied"


class TaskCategory(StrEnum):
    """Canonical routing task categories (ADR-001)."""

    LOCAL_READ_ONLY = "LOCAL_READ_ONLY"
    LOCAL_PROPOSE_CHANGE = "LOCAL_PROPOSE_CHANGE"
    HOST_AGENT_RECOMMENDED = "HOST_AGENT_RECOMMENDED"
    REJECTED = "REJECTED"


class TaskStatus(StrEnum):
    """Lifecycle status of a routed task."""

    PENDING = "pending"
    ROUTED = "routed"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


class RiskLevel(StrEnum):
    """Task-level risk classification."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class FileRiskClass(StrEnum):
    """Per-file risk classes (SECURITY §4.1)."""

    R0 = "R0"
    R1 = "R1"
    R2 = "R2"
    R3 = "R3"


class Permission(StrEnum):
    """Canonical tool permission vocabulary (ARCHITECTURE §6.1)."""

    WORKSPACE_READ = "workspace.read"
    WORKSPACE_PROPOSE_CHANGE = "workspace.propose_change"
    WORKSPACE_APPLY_APPROVED_CHANGE = "workspace.apply_approved_change"
    LOGS_READ = "logs.read"
    GIT_READ = "git.read"
    WEB_SEARCH = "web.search"
    WEB_FETCH_PUBLIC = "web.fetch_public"
    MODEL_INFER = "model.infer"
    SYSTEM_STATUS = "system.status"
    APPROVAL_WRITE = "approval.write"
