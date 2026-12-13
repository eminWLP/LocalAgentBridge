"""Optional SearXNG JSON search client (ADR-010)."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote_plus

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError
from localagentbridge.infrastructure.providers.endpoint_policy import validate_provider_endpoint
from localagentbridge.infrastructure.providers.http_transport import (
    HttpTransport,
    UrllibHttpTransport,
    decode_json_response,
)


@dataclass(frozen=True, slots=True)
class SearchResultItem:
    """Single parsed SearXNG result with source metadata."""

    title: str
    url: str
    snippet: str
    engine: str | None = None


class SearxngClient:
    """Client for a configured SearXNG instance."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        allow_non_loopback: bool = False,
        transport: HttpTransport | None = None,
    ) -> None:
        self._base_url: str | None = (
            validate_provider_endpoint(
                base_url,
                allow_non_loopback=allow_non_loopback,
                provider="searxng",
            )
            if base_url is not None
            else None
        )
        self._transport: HttpTransport = transport or UrllibHttpTransport()

    @property
    def is_configured(self) -> bool:
        return self._base_url is not None

    def search(self, query: str, *, max_results: int = 5) -> list[SearchResultItem]:
        if self._base_url is None:
            raise LABError(ErrorCode.UNCONFIGURED, "SearXNG search is not configured.")
        clean_q = query.strip()
        if not clean_q:
            raise LABError(ErrorCode.INVALID_RESPONSE, "Search query must not be empty.")

        url = f"{self._base_url}/search?q={quote_plus(clean_q)}&format=json"
        resp = self._transport.request("GET", url, timeout_seconds=10.0)
        data = decode_json_response(resp, provider="searxng")
        raw_results = data.get("results")
        if not isinstance(raw_results, list):
            return []

        items: list[SearchResultItem] = []
        for entry in raw_results[:max_results]:
            if not isinstance(entry, dict):
                continue
            items.append(
                SearchResultItem(
                    title=str(entry.get("title", "")),
                    url=str(entry.get("url", "")),
                    snippet=str(entry.get("content", ""))[:500],
                    engine=str(entry["engine"]) if "engine" in entry else None,
                )
            )
        return items
