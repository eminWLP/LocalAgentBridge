from __future__ import annotations

import json
from collections.abc import Callable
from threading import Event
from typing import Any

import pytest

from localagentbridge.domain.entities import ChatMessage, ChatOptions
from localagentbridge.domain.enums import ErrorCode, ProviderKind, ProviderStatus
from localagentbridge.domain.errors import ProviderError
from localagentbridge.infrastructure.providers.http_transport import HttpResponse
from localagentbridge.infrastructure.providers.llamacpp import LlamaCppProvider
from localagentbridge.infrastructure.providers.ollama import OllamaProvider


class MockTransport:
    def __init__(self, handler: Callable[[str, str, dict[str, Any] | None], HttpResponse]) -> None:
        self._handler = handler
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> HttpResponse:
        self.calls.append((method, url, json_body))
        return self._handler(method, url, json_body)


def _json_response(payload: dict[str, Any], status_code: int = 200) -> HttpResponse:
    return HttpResponse(status_code=status_code, body=json.dumps(payload).encode("utf-8"))


def test_ollama_health_list_chat_and_capabilities() -> None:
    def handler(method: str, url: str, body: dict[str, Any] | None) -> HttpResponse:
        if url.endswith("/api/version"):
            return _json_response({"version": "0.5.1"})
        if url.endswith("/api/tags"):
            return _json_response({"models": [{"name": "qwen3:8b", "size": 1234, "digest": "abc"}]})
        if url.endswith("/api/chat"):
            return _json_response(
                {
                    "model": "qwen3:8b",
                    "message": {"role": "assistant", "content": "Merhaba"},
                    "done": True,
                    "prompt_eval_count": 10,
                    "eval_count": 5,
                }
            )
        if url.endswith("/api/show"):
            return _json_response(
                {
                    "capabilities": ["completion", "tools"],
                    "model_info": {"qwen3.context_length": 32768},
                }
            )
        raise AssertionError(f"Unexpected request: {method} {url}")

    provider = OllamaProvider(transport=MockTransport(handler))
    health = provider.health()
    assert health.status == ProviderStatus.HEALTHY
    assert health.version == "0.5.1"

    models = provider.list_models()
    assert len(models) == 1
    assert models[0].model_id == "qwen3:8b"
    assert models[0].provider == ProviderKind.OLLAMA

    result = provider.chat(
        [ChatMessage(role="user", content="Selam")],
        ChatOptions(model="qwen3:8b", max_tokens=64),
    )
    assert result.content == "Merhaba"
    assert result.prompt_tokens == 10
    assert result.completion_tokens == 5

    caps = provider.capabilities("qwen3:8b")
    assert caps.verified is True
    assert caps.supports_chat is True
    assert caps.supports_tool_calling is True
    assert caps.context_length == 32768
    provider.close()


def test_ollama_cancellation_and_errors() -> None:
    def failing_handler(method: str, url: str, body: dict[str, Any] | None) -> HttpResponse:
        raise ProviderError(ErrorCode.TIMEOUT, "timed out", retryable=True)

    provider = OllamaProvider(transport=MockTransport(failing_handler))
    health = provider.health()
    assert health.status == ProviderStatus.UNAVAILABLE

    cancel = Event()
    cancel.set()
    with pytest.raises(ProviderError) as exc_info:
        provider.chat(
            [ChatMessage(role="user", content="hi")],
            ChatOptions(model="qwen3:8b"),
            cancel_event=cancel,
        )
    assert exc_info.value.code == ErrorCode.CANCELLED


def test_llamacpp_unconfigured_and_configured() -> None:
    unconfigured = LlamaCppProvider()
    assert unconfigured.health().status == ProviderStatus.UNAVAILABLE
    with pytest.raises(ProviderError) as exc_info:
        unconfigured.list_models()
    assert exc_info.value.code == ErrorCode.UNCONFIGURED

    def handler(method: str, url: str, body: dict[str, Any] | None) -> HttpResponse:
        if url.endswith("/health"):
            return _json_response({"status": "ok"})
        if url.endswith("/v1/models"):
            return _json_response({"data": [{"id": "local-gguf"}]})
        if url.endswith("/v1/chat/completions"):
            return _json_response(
                {
                    "model": "local-gguf",
                    "choices": [{"message": {"role": "assistant", "content": "OK"}}],
                    "usage": {"prompt_tokens": 4, "completion_tokens": 2},
                }
            )
        raise AssertionError(f"Unexpected request: {method} {url}")

    configured = LlamaCppProvider("http://127.0.0.1:8080", transport=MockTransport(handler))
    assert configured.health().status == ProviderStatus.HEALTHY
    assert [m.model_id for m in configured.list_models()] == ["local-gguf"]
    chat = configured.chat(
        [ChatMessage(role="user", content="ping")],
        ChatOptions(model="local-gguf", max_tokens=16),
    )
    assert chat.content == "OK"
    assert configured.capabilities("local-gguf").verified is True
    configured.close()
