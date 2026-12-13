"""CLI-only Ollama pull helper (ADR-010 §4). Never imported by runtime or MCP."""

from __future__ import annotations

from typing import Any

from localagentbridge.domain.enums import ErrorCode, ProviderKind
from localagentbridge.domain.errors import ProviderError
from localagentbridge.infrastructure.providers.endpoint_policy import validate_provider_endpoint
from localagentbridge.infrastructure.providers.http_transport import (
    HttpTransport,
    UrllibHttpTransport,
    decode_json_response,
)


def pull_ollama_model_cli(
    base_url: str,
    model_id: str,
    *,
    allow_non_loopback: bool = False,
    confirmed: bool = False,
    timeout_seconds: float = 300.0,
    transport: HttpTransport | None = None,
) -> dict[str, Any]:
    """Pull an Ollama model only after explicit interactive CLI confirmation."""
    if not confirmed:
        raise ProviderError(
            ErrorCode.PERMISSION_DENIED,
            "Model pull requires explicit confirmation (ADR-010 §4).",
            provider=ProviderKind.OLLAMA,
        )
    clean_model = model_id.strip()
    if not clean_model:
        raise ProviderError(
            ErrorCode.INVALID_RESPONSE,
            "Model identifier must not be empty.",
            provider=ProviderKind.OLLAMA,
        )
    normalized = validate_provider_endpoint(
        base_url,
        allow_non_loopback=allow_non_loopback,
        provider=ProviderKind.OLLAMA,
    )
    client = transport or UrllibHttpTransport()
    resp = client.request(
        "POST",
        f"{normalized}/api/pull",
        json_body={"name": clean_model, "stream": False},
        timeout_seconds=timeout_seconds,
    )
    return decode_json_response(resp, provider=ProviderKind.OLLAMA)
