"""Local model discovery tool handler (Category: model)."""

from __future__ import annotations

from typing import Any

from localagentbridge.domain.enums import ProviderStatus
from localagentbridge.domain.errors import ProviderError
from localagentbridge.tools.categories import ToolContext


def handle_list_models(ctx: ToolContext, _args: dict[str, Any]) -> dict[str, Any]:
    """Return locally available free models enriched with human-readable size."""
    models_payload: list[dict[str, Any]] = []
    status = "unavailable"
    if ctx.provider is not None:
        health = ctx.provider.health()
        status = health.status.value
        if health.status == ProviderStatus.HEALTHY:
            try:
                for m in ctx.provider.list_models():
                    size_mb = (
                        round(m.size_bytes / (1024 * 1024), 1) if m.size_bytes is not None else None
                    )
                    models_payload.append(
                        {
                            "model_id": m.model_id,
                            "provider": m.provider.value,
                            "size_bytes": m.size_bytes,
                            "size_mb": size_mb,
                            "is_default": m.model_id == ctx.default_model,
                        }
                    )
            except ProviderError:
                status = ProviderStatus.DEGRADED.value
    return ctx.egress_service.filter_metadata(
        {
            "provider_status": status,
            "models": models_payload,
            "default_model": ctx.default_model,
        },
        provenance="lab.list_models",
    ).to_dict()
