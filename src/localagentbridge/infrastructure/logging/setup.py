"""Logging configuration writing diagnostics to stderr and rotating log files."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from localagentbridge.infrastructure.logging.redaction import RedactionFilter


def configure_logging(
    level: str = "INFO",
    *,
    log_file: Path | None = None,
    max_bytes: int = 1024 * 1024,
    backup_count: int = 3,
) -> logging.Logger:
    """Configure logger with RedactionFilter on stderr and optional rotating file."""
    logger = logging.getLogger("localagentbridge")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    if not logger.handlers:
        stderr_handler = logging.StreamHandler(sys.stderr)
        stderr_handler.setFormatter(formatter)
        stderr_handler.addFilter(RedactionFilter())
        logger.addHandler(stderr_handler)

    if log_file is not None:
        resolved = str(log_file)
        existing = [
            h
            for h in logger.handlers
            if isinstance(h, RotatingFileHandler) and h.baseFilename == resolved
        ]
        if not existing:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                resolved,
                maxBytes=max_bytes,
                backupCount=backup_count,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            file_handler.addFilter(RedactionFilter())
            logger.addHandler(file_handler)

    return logger
