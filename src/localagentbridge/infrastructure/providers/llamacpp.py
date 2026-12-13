"""Optional llama.cpp (llama-server) provider adapter."""

from __future__ import annotations

from collections.abc import Sequence
from threading import Event
from typing import Any

from localagentbridge.domain.entities import (
    CapabilityProfile,
    ChatMessage,
    ChatOptions,
    ChatResult,
    ModelInfo,
    ProviderHealth,
)
from localagentbridge.domain.enums import ErrorCode, ProviderKind, ProviderStatus
from localagentbridge.domain.errors import ProviderError
from localagentbridge.infrastructure.providers.endpoint_policy import validate_provider_endpoint
from localagentbridge.infrastructure.providers.http_transport import (
    HttpTransport,
    UrllibHttpTransport,
    decode_json_response,
)


class LlamaCppProvider:
    """Optional adapter for a separately started llama-server."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        allow_non_loopback: bool = False,
        timeout_seconds: float = 10.0,
        transport: HttpTransport | None = None,
    ) -> None:
        self._base_url: str | None = (
            validate_provider_endpoint(
                base_url,
                allow_non_loopback=allow_non_loopback,
                provider=ProviderKind.LLAMACPP,
            )
            if base_url is not None
            else None
        )
        self._timeout_seconds = timeout_seconds
        self._transport: HttpTransport = transport or UrllibHttpTransport()

    @property
    def base_url(self) -> str | None:
        """Configured base URL, or None if unconfigured."""
        return self._base_url

    def _require_endpoint(self) -> str:
        if self._base_url is None:
            raise ProviderError(
                ErrorCode.UNCONFIGURED,
                "llama.cpp endpoint is not configured.",
                provider=ProviderKind.LLAMACPP,
            )
        return self._base_url

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float | None = None,
        cancel_event: Event | None = None,
    ) -> dict[str, Any]:
        base = self._require_endpoint()
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderError(
                ErrorCode.CANCELLED,
                "llama.cpp request was cancelled before dispatch.",
                provider=ProviderKind.LLAMACPP,
            )
        url = f"{base}{path}"
        effective_timeout = timeout_seconds or self._timeout_seconds
        try:
            response = self._transport.request(
                method.upper(),
                url,
                json_body=json_body,
                timeout_seconds=effective_timeout,
            )
        except ProviderError as exc:
            if exc.provider is None:
                raise ProviderError(
                    exc.code,
                    exc.message,
                    provider=ProviderKind.LLAMACPP,
                    retryable=exc.retryable,
                ) from exc
            raise
        return decode_json_response(
            response,
            provider=ProviderKind.LLAMACPP,
            cancel_event=cancel_event,
        )

    def health(self) -> ProviderHealth:
        """Return clean degraded/unavailable state when missing or unreachable."""
        if self._base_url is None:
            return ProviderHealth(
                provider=ProviderKind.LLAMACPP,
                status=ProviderStatus.UNAVAILABLE,
                endpoint=None,
                detail="llama-server endpoint is not configured.",
            )
        try:
            data = self._request("GET", "/health")
            raw_status = str(data.get("status", "ok")).lower()
            status = (
                ProviderStatus.HEALTHY
                if raw_status in {"ok", "healthy"}
                else ProviderStatus.DEGRADED
            )
            return ProviderHealth(
                provider=ProviderKind.LLAMACPP,
                status=status,
                endpoint=self._base_url,
                detail=raw_status,
            )
        except ProviderError as exc:
            return ProviderHealth(
                provider=ProviderKind.LLAMACPP,
                status=ProviderStatus.UNAVAILABLE,
                endpoint=self._base_url,
                detail=exc.message,
            )

    def list_models(self) -> list[ModelInfo]:
        """List models via GET /v1/models."""
        data = self._request("GET", "/v1/models")
        raw_models = data.get("data")
        if not isinstance(raw_models, list):
            raise ProviderError(
                ErrorCode.INVALID_RESPONSE,
                "llama-server /v1/models response missing 'data' list.",
                provider=ProviderKind.LLAMACPP,
            )
        return [
            ModelInfo(model_id=str(item["id"]), provider=ProviderKind.LLAMACPP)
            for item in raw_models
            if isinstance(item, dict) and "id" in item
        ]

    def chat(
        self,
        messages: Sequence[ChatMessage],
        options: ChatOptions,
        cancel_event: Event | None = None,
    ) -> ChatResult:
        """Run a bounded chat completion via POST /v1/chat/completions."""
        payload: dict[str, Any] = {
            "model": options.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": options.temperature,
            "stream": False,
        }
        if options.max_tokens is not None:
            payload["max_tokens"] = options.max_tokens

        data = self._request(
            "POST",
            "/v1/chat/completions",
            json_body=payload,
            timeout_seconds=options.timeout_seconds,
            cancel_event=cancel_event,
        )
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError(
                ErrorCode.INVALID_RESPONSE,
                "llama-server /v1/chat/completions response missing 'choices'.",
                provider=ProviderKind.LLAMACPP,
            )
        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        if not isinstance(message, dict) or "content" not in message:
            raise ProviderError(
                ErrorCode.INVALID_RESPONSE,
                "llama-server choice missing 'message.content'.",
                provider=ProviderKind.LLAMACPP,
            )
        raw_usage = data.get("usage")
        usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        return ChatResult(
            model=str(data.get("model", options.model)),
            content=str(message["content"]),
            provider=ProviderKind.LLAMACPP,
            done=True,
            prompt_tokens=int(prompt_tokens) if isinstance(prompt_tokens, int) else None,
            completion_tokens=(
                int(completion_tokens) if isinstance(completion_tokens, int) else None
            ),
        )

    def capabilities(self, model_id: str) -> CapabilityProfile:
        """Report conservative capabilities from server probe; never from model name."""
        health = self.health()
        if health.status != ProviderStatus.HEALTHY:
            return CapabilityProfile(
                model_id=model_id,
                provider=ProviderKind.LLAMACPP,
                verified=False,
                notes=(f"Server not healthy: {health.detail or health.status}",),
            )
        return CapabilityProfile(
            model_id=model_id,
            provider=ProviderKind.LLAMACPP,
            verified=True,
            supports_chat=True,
            supports_embeddings=False,
            supports_tool_calling=False,
            supports_structured_output=False,
            notes=("Verified via llama-server health probe",),
        )

    def close(self) -> None:
        """No persistent socket pool to close in stdlib urllib transport."""
        return None
