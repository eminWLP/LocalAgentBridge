"""Search port for web search adapters (ADR-010)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SearchResultDTO:
    """Port-level search result item."""

    title: str
    url: str
    snippet: str
    engine: str | None = None


class SearchPort(Protocol):
    """Contract for optional configured search engines."""

    @property
    def is_configured(self) -> bool:
        """Return True if a search endpoint is configured."""
        ...

    def search(self, query: str, *, max_results: int = 5) -> list[SearchResultDTO]:
        """Execute a bounded web search."""
        ...
