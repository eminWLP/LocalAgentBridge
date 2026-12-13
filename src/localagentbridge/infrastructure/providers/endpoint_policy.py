"""Endpoint validation policy for local model providers (ADR-010)."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import ProviderError

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1"})


def validate_provider_endpoint(
    base_url: str,
    *,
    allow_non_loopback: bool = False,
    provider: str | None = None,
) -> str:
    """Validate and normalize a provider base URL against ADR-010.

    Default loopback address is ``127.0.0.1`` (or ``::1``). Non-loopback
    endpoints (including ``localhost`` or LAN IPs) are refused unless
    ``allow_non_loopback=True`` is explicitly enabled.
    """
    raw = base_url.strip()
    if not raw:
        raise ProviderError(
            ErrorCode.ENDPOINT_REFUSED,
            "Provider endpoint URL must not be empty.",
            provider=provider,
        )

    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ProviderError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Unsupported URL scheme {parsed.scheme!r}; only http and https are allowed.",
            provider=provider,
        )

    if parsed.username is not None or parsed.password is not None:
        raise ProviderError(
            ErrorCode.ENDPOINT_REFUSED,
            "Provider endpoint URL must not contain credentials.",
            provider=provider,
        )

    hostname = parsed.hostname
    if not hostname:
        raise ProviderError(
            ErrorCode.ENDPOINT_REFUSED,
            "Provider endpoint URL must include a hostname.",
            provider=provider,
        )

    if not allow_non_loopback and not _is_loopback_literal(hostname):
        raise ProviderError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Non-loopback provider endpoint {hostname!r} is refused by default (ADR-010).",
            provider=provider,
        )

    return raw.rstrip("/")


def _is_loopback_literal(hostname: str) -> bool:
    if hostname in _LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False
