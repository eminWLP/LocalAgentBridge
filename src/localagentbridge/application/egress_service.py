"""Host-facing egress policy and secret redaction (ADR-005)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode, FileRiskClass
from localagentbridge.domain.errors import PolicyViolationError

DEFAULT_EXCERPT_CAP_BYTES = 4096

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[^\s'\";,]{4,}"),
    re.compile(r"(?i)authorization\s*:\s*(?:bearer|basic)\s+[^\s'\";,]+"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{8,}"),
    re.compile(r"(https?://)([^:\s/@]+:[^@\s/@]+@)"),
    re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{16,})\b"),
)


def redact_secrets(text: str) -> str:
    """Scrub common secret/token/credential patterns from host-bound text."""
    redacted = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 2 and "https?://" in pattern.pattern:
            redacted = pattern.sub(r"\1[REDACTED]@", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


@dataclass(frozen=True, slots=True)
class EgressEnvelope:
    """Standardized host-facing response wrapper with provenance."""

    egress_mode: str
    provenance: str
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "egress_mode": self.egress_mode,
            "provenance": self.provenance,
            "payload": self.payload,
        }


class EgressService:
    """Enforces ADR-005 egress modes on every host-facing response."""

    def __init__(self, *, excerpt_cap_bytes: int = DEFAULT_EXCERPT_CAP_BYTES) -> None:
        self._excerpt_cap_bytes = excerpt_cap_bytes

    def filter_metadata(
        self,
        payload: dict[str, Any],
        *,
        provenance: str = "lab.metadata",
    ) -> EgressEnvelope:
        """Return metadata-only response (never includes raw file contents)."""
        sanitized = {
            k: (redact_secrets(v) if isinstance(v, str) else v)
            for k, v in payload.items()
            if k not in {"content", "excerpt", "diff_body", "raw_text"}
        }
        return EgressEnvelope(
            egress_mode="metadata",
            provenance=provenance,
            payload=sanitized,
        )

    def filter_summary(
        self,
        workspace: WorkspaceRecord,
        summary_text: str,
        *,
        metadata: dict[str, Any] | None = None,
        max_bytes: int = DEFAULT_EXCERPT_CAP_BYTES,
    ) -> EgressEnvelope:
        """Return local-model-derived summary if workspace permits summary or excerpts."""
        if workspace.egress_mode not in {"summary", "excerpts"}:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Workspace {workspace.workspace_id!r} egress mode is {workspace.egress_mode!r}; "
                "summary egress requires opt-in.",
            )
        bounded = _truncate_utf8(
            redact_secrets(summary_text), min(max_bytes, self._excerpt_cap_bytes)
        )
        body: dict[str, Any] = dict(metadata or {})
        body["summary"] = bounded
        return EgressEnvelope(
            egress_mode="summary",
            provenance="lab.local_model_derived",
            payload=body,
        )

    def filter_excerpt(
        self,
        workspace: WorkspaceRecord,
        raw_text: str,
        *,
        risk_class: FileRiskClass = FileRiskClass.R0,
        metadata: dict[str, Any] | None = None,
    ) -> EgressEnvelope:
        """Return bounded, redacted excerpt only when workspace opted into 'excerpts'."""
        if workspace.egress_mode != "excerpts":
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Workspace {workspace.workspace_id!r} has not opted into 'excerpts' egress.",
            )
        if risk_class == FileRiskClass.R3:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                "Excerpts are never allowed for R3 files (ADR-005).",
            )
        bounded = _truncate_utf8(redact_secrets(raw_text), self._excerpt_cap_bytes)
        body: dict[str, Any] = dict(metadata or {})
        body["excerpt"] = bounded
        return EgressEnvelope(
            egress_mode="excerpts",
            provenance="lab.workspace_excerpt",
            payload=body,
        )


def _truncate_utf8(text: str, max_bytes: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore")
