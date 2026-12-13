"""Ollama provider adapter with ADR-010 runtime endpoint allowlist."""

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

OLLAMA_RUNTIME_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/version"),
        ("GET", "/api/tags"),
        ("GET", "/api/ps"),
        ("POST", "/api/show"),
        ("POST", "/api/chat"),
        ("POST", "/api/generate"),
        ("POST", "/api/embed"),
    }
)


class OllamaProvider:
    """Local Ollama adapter implementing ModelProvider."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        *,
        allow_non_loopback: bool = False,
        timeout_seconds: float = 10.0,
        transport: HttpTransport | None = None,
    ) -> None:
        self._base_url = validate_provider_endpoint(
            base_url,
            allow_non_loopback=allow_non_loopback,
            provider=ProviderKind.OLLAMA,
        )
        self._timeout_seconds = timeout_seconds
        self._transport: HttpTransport = transport or UrllibHttpTransport()

    @property
    def base_url(self) -> str:
        """Normalized base URL."""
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
        normalized_method = method.upper()
        if (normalized_method, path) not in OLLAMA_RUNTIME_ALLOWLIST:
            raise ProviderError(
                ErrorCode.DISALLOWED_ENDPOINT,
                f"Ollama runtime endpoint {normalized_method} {path} is forbidden by ADR-010.",
                provider=ProviderKind.OLLAMA,
            )

        if cancel_event is not None and cancel_event.is_set():
            raise ProviderError(
                ErrorCode.CANCELLED,
                "Ollama request was cancelled before dispatch.",
                provider=ProviderKind.OLLAMA,
            )

        url = f"{self._base_url}{path}"
        effective_timeout = timeout_seconds or self._timeout_seconds
        try:
            response = self._transport.request(
                normalized_method,
                url,
                json_body=json_body,
                timeout_seconds=effective_timeout,
            )
        except ProviderError as exc:
            if exc.provider is None:
                raise ProviderError(
                    exc.code,
                    exc.message,
                    provider=ProviderKind.OLLAMA,
                    retryable=exc.retryable,
                ) from exc
            raise
        return decode_json_response(
            response,
            provider=ProviderKind.OLLAMA,
            cancel_event=cancel_event,
        )

    def health(self) -> ProviderHealth:
        """Check Ollama server health via GET /api/version."""
        try:
            data = self._request("GET", "/api/version")
            version = str(data.get("version", "")) or None
            return ProviderHealth(
                provider=ProviderKind.OLLAMA,
                status=ProviderStatus.HEALTHY,
                endpoint=self._base_url,
                version=version,
            )
        except ProviderError as exc:
            return ProviderHealth(
                provider=ProviderKind.OLLAMA,
                status=ProviderStatus.UNAVAILABLE,
                endpoint=self._base_url,
                detail=exc.message,
            )

    def list_models(self) -> list[ModelInfo]:
        """List locally installed models via GET /api/tags."""
        data = self._request("GET", "/api/tags")
        raw_models = data.get("models")
        if not isinstance(raw_models, list):
            raise ProviderError(
                ErrorCode.INVALID_RESPONSE,
                "Ollama /api/tags response missing 'models' list.",
                provider=ProviderKind.OLLAMA,
            )
        models: list[ModelInfo] = []
        for item in raw_models:
            if not isinstance(item, dict) or "name" not in item:
                continue
            size_val = item.get("size")
            models.append(
                ModelInfo(
                    model_id=str(item["name"]),
                    provider=ProviderKind.OLLAMA,
                    size_bytes=int(size_val) if isinstance(size_val, int) else None,
                    digest=str(item["digest"]) if "digest" in item else None,
                )
            )
        return models

    def chat(
        self,
        messages: Sequence[ChatMessage],
        options: ChatOptions,
        cancel_event: Event | None = None,
    ) -> ChatResult:
        """Run a non-streaming bounded chat completion via POST /api/chat."""
        payload: dict[str, Any] = {
            "model": options.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": options.temperature},
        }
        if options.max_tokens is not None:
            payload["options"]["num_predict"] = options.max_tokens

        data = self._request(
            "POST",
            "/api/chat",
            json_body=payload,
            timeout_seconds=options.timeout_seconds,
            cancel_event=cancel_event,
        )
        message_obj = data.get("message")
        if not isinstance(message_obj, dict) or "content" not in message_obj:
            raise ProviderError(
                ErrorCode.INVALID_RESPONSE,
                "Ollama /api/chat response missing 'message.content'.",
                provider=ProviderKind.OLLAMA,
            )
        prompt_eval = data.get("prompt_eval_count")
        eval_count = data.get("eval_count")
        return ChatResult(
            model=str(data.get("model", options.model)),
            content=str(message_obj["content"]),
            provider=ProviderKind.OLLAMA,
            done=bool(data.get("done", True)),
            prompt_tokens=int(prompt_eval) if isinstance(prompt_eval, int) else None,
            completion_tokens=int(eval_count) if isinstance(eval_count, int) else None,
        )

    def capabilities(self, model_id: str) -> CapabilityProfile:
        """Probe model capabilities via POST /api/show; never infer from model name."""
        try:
            data = self._request("POST", "/api/show", json_body={"model": model_id})
        except ProviderError as exc:
            return CapabilityProfile(
                model_id=model_id,
                provider=ProviderKind.OLLAMA,
                verified=False,
                notes=(f"Probe failed: {exc.message}",),
            )

        raw_caps = data.get("capabilities")
        caps_set = {str(c).lower() for c in raw_caps} if isinstance(raw_caps, list) else set()
        context_length: int | None = None
        model_info = data.get("model_info")
        if isinstance(model_info, dict):
            for key, value in model_info.items():
                if key.endswith(".context_length") and isinstance(value, int):
                    context_length = value
                    break

        return CapabilityProfile(
            model_id=model_id,
            provider=ProviderKind.OLLAMA,
            verified=True,
            supports_chat="completion" in caps_set or not caps_set,
            supports_embeddings="embedding" in caps_set,
            supports_tool_calling="tools" in caps_set,
            supports_structured_output=False,
            context_length=context_length,
            notes=("Probed via /api/show",),
        )

    def close(self) -> None:
        """No persistent socket pool to close in stdlib urllib transport."""
        return None
