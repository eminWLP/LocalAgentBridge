"""Logging configuration writing diagnostics to stderr (never stdout for MCP)."""

from __future__ import annotations

import logging
import sys

from localagentbridge.infrastructure.logging.redaction import RedactionFilter


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure the localagentbridge logger with RedactionFilter on stderr."""
    logger = logging.getLogger("localagentbridge")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        handler.addFilter(RedactionFilter())
        logger.addHandler(handler)
    return logger
