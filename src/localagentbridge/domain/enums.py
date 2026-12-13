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
    """Structured error codes for provider and policy failures."""

    ENDPOINT_REFUSED = "endpoint_refused"
    DISALLOWED_ENDPOINT = "disallowed_endpoint"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    CONNECTION_ERROR = "connection_error"
    HTTP_ERROR = "http_error"
    INVALID_RESPONSE = "invalid_response"
    UNCONFIGURED = "unconfigured"
