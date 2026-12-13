"""System & hardware status tool handler (Category: system)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from localagentbridge import __version__
from localagentbridge.tools.categories import ToolContext


def handle_system_status(ctx: ToolContext, _args: dict[str, Any]) -> dict[str, Any]:
    """Return provider health, version, RAM/VRAM snapshot, and tool category counts."""
    health = ctx.probe_provider_health()
    resources = ctx.resource_collector()
    category_counts = dict(sorted(Counter(s.category for s in ctx.registry.list_all()).items()))
    return ctx.egress_service.filter_metadata(
        {
            "version": __version__,
            "default_provider": health.provider.value,
            "provider_status": health.status.value,
            "provider_version": health.version,
            "ram_free_mb": resources.ram_free_mb,
            "vram_free_mb": resources.vram_free_mb,
            "searxng_configured": ctx.searxng_configured,
            "tool_categories": category_counts,
        },
        provenance="lab.system_status",
    ).to_dict()
