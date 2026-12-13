"""Structured domain errors."""

from __future__ import annotations

from localagentbridge.domain.enums import ErrorCode


class LABError(Exception):
    """Base error for LocalAgentBridge."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ProviderError(LABError):
    """Structured error raised by model provider adapters."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        provider: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(code, message)
        self.provider = provider
        self.retryable = retryable
