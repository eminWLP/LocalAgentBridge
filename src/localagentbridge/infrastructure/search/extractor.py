"""HTML/text extraction for fetched pages (untrusted content)."""

from __future__ import annotations

import re

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def extract_plain_text(html_or_text: str, *, max_chars: int = 8000) -> str:
    """Strip HTML tags and normalize whitespace with a strict character bound."""
    without_scripts = re.sub(
        r"(?is)<(script|style)[^>]*>.*?</\1>",
        " ",
        html_or_text,
    )
    stripped = _TAG_RE.sub(" ", without_scripts)
    normalized = _WS_RE.sub(" ", stripped).strip()
    return normalized[:max_chars]
