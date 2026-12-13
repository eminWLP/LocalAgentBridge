"""Minimal HTTP JSON transport over stdlib urllib for local provider adapters."""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from threading import Event
from typing import Any, Protocol

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import ProviderError


@dataclass(frozen=True, slots=True)
class HttpResponse:
    """Raw HTTP response wrapper."""

    status_code: int
    body: bytes


class HttpTransport(Protocol):
    """Transport abstraction enabling deterministic unit tests without network."""

    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> HttpResponse:
        """Execute an HTTP request and return the response."""
        ...


class UrllibHttpTransport:
    """Default stdlib urllib transport."""

    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        timeout_seconds: float = 10.0,
    ) -> HttpResponse:
        data: bytes | None = None
        headers: dict[str, str] = {"Accept": "application/json"}
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url=url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                return HttpResponse(status_code=int(resp.status), body=resp.read())
        except urllib.error.HTTPError as exc:
            raise ProviderError(
                ErrorCode.HTTP_ERROR,
                f"HTTP {exc.code} from {url}",
                retryable=exc.code >= 500,
            ) from exc
        except TimeoutError as exc:
            raise ProviderError(
                ErrorCode.TIMEOUT,
                f"Request to {url} timed out after {timeout_seconds}s",
                retryable=True,
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise ProviderError(
                    ErrorCode.TIMEOUT,
                    f"Request to {url} timed out after {timeout_seconds}s",
                    retryable=True,
                ) from exc
            raise ProviderError(
                ErrorCode.CONNECTION_ERROR,
                f"Connection failed for {url}: {exc.reason}",
                retryable=True,
            ) from exc


def decode_json_response(
    response: HttpResponse,
    *,
    provider: str,
    cancel_event: Event | None = None,
) -> dict[str, Any]:
    """Decode a JSON object response and enforce cancellation checks."""
    if cancel_event is not None and cancel_event.is_set():
        raise ProviderError(
            ErrorCode.CANCELLED,
            "Provider request was cancelled.",
            provider=provider,
        )
    if response.status_code >= 400:
        raise ProviderError(
            ErrorCode.HTTP_ERROR,
            f"HTTP {response.status_code} from {provider}",
            provider=provider,
            retryable=response.status_code >= 500,
        )
    try:
        parsed = json.loads(response.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError(
            ErrorCode.INVALID_RESPONSE,
            f"Invalid JSON response from {provider}: {exc}",
            provider=provider,
        ) from exc
    if not isinstance(parsed, dict):
        raise ProviderError(
            ErrorCode.INVALID_RESPONSE,
            f"Expected JSON object from {provider}.",
            provider=provider,
        )
    return parsed
