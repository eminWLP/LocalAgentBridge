"""Structured local log diagnostics tool handler (Category: logs)."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from localagentbridge.application.egress_service import redact_secrets
from localagentbridge.domain.entities import ChatMessage, ChatOptions
from localagentbridge.domain.enums import ProviderStatus
from localagentbridge.domain.errors import ProviderError
from localagentbridge.tools.categories import ToolContext

_TIMESTAMP_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?)\b")
_DIGITS_RE = re.compile(r"\b\d+\b")


def _normalize_signature(line: str) -> str:
    cleaned = redact_secrets(line.strip())
    cleaned = _TIMESTAMP_RE.sub("<TS>", cleaned)
    cleaned = _DIGITS_RE.sub("<N>", cleaned)
    return cleaned[:160]


def analyze_log_text(text: str) -> dict[str, Any]:
    """Deterministically parse log severity counts, timestamp span, and error clusters."""
    lines = text.splitlines()
    severity_counts: dict[str, int] = {
        "critical": 0,
        "error": 0,
        "warning": 0,
        "info": 0,
    }
    error_signatures: Counter[str] = Counter()
    timestamps: list[str] = []

    for line in lines:
        lower = line.lower()
        ts_match = _TIMESTAMP_RE.search(line)
        if ts_match:
            timestamps.append(ts_match.group(1))
        if "critical" in lower or "fatal" in lower:
            severity_counts["critical"] += 1
            error_signatures[_normalize_signature(line)] += 1
        elif "error" in lower or "exception" in lower or "traceback" in lower:
            severity_counts["error"] += 1
            error_signatures[_normalize_signature(line)] += 1
        elif "warn" in lower:
            severity_counts["warning"] += 1
        elif "info" in lower:
            severity_counts["info"] += 1

    return {
        "line_count": len(lines),
        "error_line_count": severity_counts["error"] + severity_counts["critical"],
        "severity_counts": severity_counts,
        "first_timestamp": timestamps[0] if timestamps else None,
        "last_timestamp": timestamps[-1] if timestamps else None,
        "top_error_signatures": [
            {"signature": sig, "count": cnt} for sig, cnt in error_signatures.most_common(5)
        ],
    }


def handle_analyze_logs(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Analyze a bounded log file with deterministic clustering and optional local LLM summary."""
    ws_id = str(args["workspace_id"])
    rel = str(args["relative_path"])
    ws, is_vault = ctx.resolve_workspace_or_vault(ws_id)
    if is_vault and ctx.vault_service is not None:
        text = ctx.vault_service.read_note_text_bounded(ws_id, rel)
    else:
        text = ctx.workspace_service.read_text(ws_id, rel)

    parsed = analyze_log_text(text)
    log_meta: dict[str, Any] = {
        "workspace_id": ws.workspace_id,
        "relative_path": rel,
        **parsed,
    }
    if (
        ctx.provider is not None
        and ws.egress_mode in {"summary", "excerpts"}
        and ctx.probe_provider_health().status == ProviderStatus.HEALTHY
    ):
        try:
            snippet = redact_secrets(text)[:4000]
            res = ctx.provider.chat(
                [
                    ChatMessage(
                        role="user",
                        content=f"Summarize key errors in this log:\n{snippet}",
                    )
                ],
                ChatOptions(model=ctx.default_model, max_tokens=256),
            )
            return ctx.egress_service.filter_summary(ws, res.content, metadata=log_meta).to_dict()
        except ProviderError:
            pass
    return ctx.egress_service.filter_metadata(
        log_meta,
        provenance="lab.analyze_logs",
    ).to_dict()
