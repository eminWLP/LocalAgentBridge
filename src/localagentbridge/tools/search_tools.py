"""Free local web search tool handler (Category: search, SearXNG)."""

from __future__ import annotations

from typing import Any

from localagentbridge.application.egress_service import redact_secrets
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError
from localagentbridge.tools.categories import ToolContext


def handle_search_web(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Query configured local/free SearXNG instance and return redacted metadata."""
    if not ctx.searxng_configured or ctx.search_client is None:
        raise LABError(ErrorCode.UNCONFIGURED, "SearXNG is not configured.")
    query = str(args["query"])
    search_hits = ctx.search_client.search(query)
    return ctx.egress_service.filter_metadata(
        {
            "query": query,
            "result_count": len(search_hits),
            "results": [
                {
                    "title": redact_secrets(h.title),
                    "url": h.url,
                    "engine": h.engine,
                }
                for h in search_hits
            ],
        },
        provenance="lab.search_web",
    ).to_dict()
