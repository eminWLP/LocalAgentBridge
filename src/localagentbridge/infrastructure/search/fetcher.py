"""SSRF-hardened URL validator and fetcher (SECURITY §6 & ADR-010)."""

from __future__ import annotations

import ipaddress
import socket
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError, PolicyViolationError

_ALLOWED_CONTENT_TYPES = ("text/html", "text/plain")
_MAX_REDIRECTS = 3
_MAX_RESPONSE_BYTES = 512 * 1024
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


@dataclass(frozen=True, slots=True)
class FetchedPage:
    """Fetched public web page with provenance metadata."""

    url: str
    final_url: str
    content_type: str
    body_text: str
    untrusted: bool = True


def _is_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return False

    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_NET:
        return False

    return ip_obj.is_global


def validate_public_fetch_url(
    url: str,
    *,
    resolver: Callable[[str, int], list[str]] | None = None,
) -> tuple[str, list[str]]:
    """Validate URL scheme, credentials, port, hostname, and resolved public IPs."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise PolicyViolationError(
            ErrorCode.ENDPOINT_REFUSED,
            f"URL scheme {parsed.scheme!r} denied; only http/https allowed.",
        )

    if parsed.username is not None or parsed.password is not None:
        raise PolicyViolationError(
            ErrorCode.ENDPOINT_REFUSED,
            "URLs containing credentials are forbidden.",
        )

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port not in {80, 443}:
        raise PolicyViolationError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Port {port} denied; only ports 80 and 443 are allowed.",
        )

    hostname = (parsed.hostname or "").lower()
    if not hostname or hostname == "localhost" or hostname.endswith(".localhost"):
        raise PolicyViolationError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Local hostname {hostname!r} denied.",
        )
    if "." not in hostname:
        raise PolicyViolationError(
            ErrorCode.ENDPOINT_REFUSED,
            f"Single-label hostname {hostname!r} denied.",
        )

    resolve_fn = resolver or _default_dns_resolve
    resolved_ips = resolve_fn(hostname, port)
    if not resolved_ips:
        raise LABError(
            ErrorCode.CONNECTION_ERROR, f"DNS resolution returned no IPs for {hostname}."
        )

    for ip_str in resolved_ips:
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise PolicyViolationError(
                ErrorCode.ENDPOINT_REFUSED,
                f"Invalid resolved IP {ip_str!r}.",
            ) from exc
        if not _is_public_ip(ip_obj):
            raise PolicyViolationError(
                ErrorCode.ENDPOINT_REFUSED,
                f"Non-public IP {ip_str!r} blocked by SSRF policy.",
            )

    return url, resolved_ips


def _default_dns_resolve(hostname: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    return list({str(info[4][0]) for info in infos if info[4]})


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def safe_fetch_url(
    url: str,
    *,
    resolver: Callable[[str, int], list[str]] | None = None,
    timeout_seconds: float = 10.0,
    max_bytes: int = _MAX_RESPONSE_BYTES,
) -> FetchedPage:
    """Fetch a public HTML/plain-text page with redirect re-validation (max 3)."""
    current_url = url
    opener = urllib.request.build_opener(_NoRedirectHandler())

    for _ in range(_MAX_REDIRECTS + 1):
        validate_public_fetch_url(current_url, resolver=resolver)
        req = urllib.request.Request(
            current_url,
            headers={"User-Agent": "LocalAgentBridge/0.1", "Accept": "text/html,text/plain"},
        )
        try:
            with opener.open(req, timeout=timeout_seconds) as resp:
                status = int(resp.status)
                if 300 <= status < 400:
                    location = resp.headers.get("Location")
                    if not location:
                        raise LABError(ErrorCode.HTTP_ERROR, "Redirect without Location header.")
                    current_url = urljoin(current_url, location)
                    continue

                ctype = str(resp.headers.get("Content-Type", "")).split(";", 1)[0].strip().lower()
                if ctype and ctype not in _ALLOWED_CONTENT_TYPES:
                    raise PolicyViolationError(
                        ErrorCode.PERMISSION_DENIED,
                        f"Content-Type {ctype!r} is not allowed in MVP.",
                    )
                raw = resp.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise LABError(
                        ErrorCode.LIMIT_EXCEEDED,
                        f"Fetched response exceeds {max_bytes} byte limit.",
                    )
                return FetchedPage(
                    url=url,
                    final_url=current_url,
                    content_type=ctype or "text/plain",
                    body_text=raw.decode("utf-8", errors="replace"),
                )
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400 and exc.headers.get("Location"):
                current_url = urljoin(current_url, str(exc.headers["Location"]))
                continue
            raise LABError(ErrorCode.HTTP_ERROR, f"HTTP {exc.code} fetching {current_url}") from exc

    raise PolicyViolationError(
        ErrorCode.LIMIT_EXCEEDED,
        f"Exceeded maximum of {_MAX_REDIRECTS} redirects.",
    )
