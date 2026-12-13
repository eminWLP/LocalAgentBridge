"""SSRF-hardened URL validator and IP-pinned fetcher (SECURITY §6 & ADR-010)."""

from __future__ import annotations

import gzip
import http.client
import ipaddress
import socket
import ssl
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError, PolicyViolationError

_ALLOWED_CONTENT_TYPES = ("text/html", "text/plain")
_MAX_REDIRECTS = 3
_MAX_RESPONSE_BYTES = 512 * 1024
_MAX_DECOMPRESSED_BYTES = 1024 * 1024
_MAX_COMPRESSION_RATIO = 10.0
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


@dataclass(frozen=True, slots=True)
class FetchedPage:
    """Fetched public web page with provenance metadata."""

    url: str
    final_url: str
    pinned_ip: str
    content_type: str
    body_text: str
    untrusted: bool = True


@dataclass(frozen=True, slots=True)
class RawHttpPayload:
    """Low-level response returned by a pinned HTTP/HTTPS transport."""

    status: int
    headers: dict[str, str]
    body: bytes
    connected_ip: str


PinnedConnector = Callable[[str, str, int, str, float], RawHttpPayload]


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


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connects to *pinned_ip* directly while keeping TLS SNI bound to *sni_hostname*."""

    def __init__(
        self,
        pinned_ip: str,
        *,
        sni_hostname: str,
        port: int,
        timeout: float,
    ) -> None:
        ctx = ssl.create_default_context()
        super().__init__(
            pinned_ip,
            port=port,
            timeout=timeout,
            context=ctx,
        )
        self._sni_hostname = sni_hostname
        self._ssl_ctx = ctx

    def connect(self) -> None:
        sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._ssl_ctx.wrap_socket(sock, server_hostname=self._sni_hostname)


def _default_pinned_connect(
    scheme: str,
    hostname: str,
    port: int,
    pinned_ip: str,
    timeout_seconds: float,
    request_target: str = "/",
    max_bytes: int = _MAX_RESPONSE_BYTES,
) -> RawHttpPayload:
    conn: http.client.HTTPConnection
    if scheme == "https":
        conn = _PinnedHTTPSConnection(
            pinned_ip,
            sni_hostname=hostname,
            port=port,
            timeout=timeout_seconds,
        )
    else:
        conn = http.client.HTTPConnection(pinned_ip, port=port, timeout=timeout_seconds)

    try:
        conn.request(
            "GET",
            request_target,
            headers={
                "Host": hostname,
                "User-Agent": "LocalAgentBridge/0.1",
                "Accept": "text/html,text/plain",
                "Accept-Encoding": "gzip, deflate",
                "Connection": "close",
            },
        )
        resp = conn.getresponse()
        body = resp.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise LABError(
                ErrorCode.LIMIT_EXCEEDED,
                f"Fetched response exceeds {max_bytes} byte limit.",
            )
        headers = {k.lower(): v for k, v in resp.getheaders()}
        return RawHttpPayload(
            status=int(resp.status),
            headers=headers,
            body=body,
            connected_ip=pinned_ip,
        )
    finally:
        conn.close()


def _decompress_bounded(
    body: bytes,
    encoding: str,
    *,
    max_decompressed_bytes: int,
    max_ratio: float,
) -> bytes:
    enc = encoding.strip().lower()
    if not enc or enc == "identity":
        if len(body) > max_decompressed_bytes:
            raise LABError(
                ErrorCode.LIMIT_EXCEEDED,
                f"Response exceeds {max_decompressed_bytes} byte limit.",
            )
        return body

    if enc not in {"gzip", "deflate"}:
        raise PolicyViolationError(
            ErrorCode.PERMISSION_DENIED,
            f"Unsupported Content-Encoding {enc!r}.",
        )

    wbits = 16 + zlib.MAX_WBITS if enc == "gzip" else zlib.MAX_WBITS
    decompressor = zlib.decompressobj(wbits)
    try:
        out = decompressor.decompress(body, max_decompressed_bytes + 1)
    except (zlib.error, gzip.BadGzipFile) as exc:
        raise LABError(ErrorCode.INVALID_RESPONSE, f"Invalid {enc} payload: {exc}") from exc

    if len(out) > max_decompressed_bytes or decompressor.unconsumed_tail:
        raise LABError(
            ErrorCode.LIMIT_EXCEEDED,
            f"Decompressed response exceeds {max_decompressed_bytes} byte limit.",
        )

    compressed_len = max(1, len(body))
    if (len(out) / compressed_len) > max_ratio:
        raise LABError(
            ErrorCode.LIMIT_EXCEEDED,
            f"Decompression ratio exceeds {max_ratio:.1f}x limit.",
        )
    return out


def safe_fetch_url(
    url: str,
    *,
    resolver: Callable[[str, int], list[str]] | None = None,
    connector: PinnedConnector | None = None,
    timeout_seconds: float = 10.0,
    max_bytes: int = _MAX_RESPONSE_BYTES,
    max_decompressed_bytes: int = _MAX_DECOMPRESSED_BYTES,
    max_ratio: float = _MAX_COMPRESSION_RATIO,
) -> FetchedPage:
    """Fetch a public HTML/plain-text page with IP pinning, redirect validation, and ratio caps."""
    current_url = url
    for _ in range(_MAX_REDIRECTS + 1):
        _, resolved_ips = validate_public_fetch_url(current_url, resolver=resolver)
        pinned_ip = resolved_ips[0]
        parsed = urlparse(current_url)
        scheme = parsed.scheme
        hostname = parsed.hostname or ""
        port = parsed.port or (443 if scheme == "https" else 80)
        target = parsed.path or "/"
        if parsed.query:
            target = f"{target}?{parsed.query}"

        if connector is not None:
            raw_resp = connector(scheme, hostname, port, pinned_ip, timeout_seconds)
        else:
            raw_resp = _default_pinned_connect(
                scheme,
                hostname,
                port,
                pinned_ip,
                timeout_seconds,
                request_target=target,
                max_bytes=max_bytes,
            )

        if len(raw_resp.body) > max_bytes:
            raise LABError(
                ErrorCode.LIMIT_EXCEEDED,
                f"Fetched response exceeds {max_bytes} byte limit.",
            )

        headers = {k.lower(): v for k, v in raw_resp.headers.items()}
        if 300 <= raw_resp.status < 400:
            location = headers.get("location")
            if not location:
                raise LABError(ErrorCode.HTTP_ERROR, "Redirect without Location header.")
            current_url = urljoin(current_url, location)
            continue

        if raw_resp.status >= 400:
            raise LABError(ErrorCode.HTTP_ERROR, f"HTTP {raw_resp.status} fetching {current_url}")

        ctype = headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if ctype and ctype not in _ALLOWED_CONTENT_TYPES:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Content-Type {ctype!r} is not allowed in MVP.",
            )

        decoded_bytes = _decompress_bounded(
            raw_resp.body,
            headers.get("content-encoding", ""),
            max_decompressed_bytes=max_decompressed_bytes,
            max_ratio=max_ratio,
        )
        return FetchedPage(
            url=url,
            final_url=current_url,
            pinned_ip=raw_resp.connected_ip,
            content_type=ctype or "text/plain",
            body_text=decoded_bytes.decode("utf-8", errors="replace"),
        )

    raise PolicyViolationError(
        ErrorCode.LIMIT_EXCEEDED,
        f"Exceeded maximum of {_MAX_REDIRECTS} redirects.",
    )
