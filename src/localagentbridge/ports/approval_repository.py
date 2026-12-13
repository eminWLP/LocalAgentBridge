"""Approval persistence port (ADR-004)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from localagentbridge.domain.enums import FileRiskClass


class ApprovalStatus(StrEnum):
    """Lifecycle states of an approval record (SECURITY §4.2)."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CONSUMED = "CONSUMED"
    INVALIDATED = "INVALIDATED"


@dataclass(frozen=True, slots=True)
class ProposedFileChange:
    """Single staged file modification with preimage hash and risk class."""

    relative_path: str
    risk_class: FileRiskClass
    preimage_sha256: str
    proposed_content: str


@dataclass(frozen=True, slots=True)
class ApprovalRecord:
    """Complete approval record (SECURITY §4.2)."""

    task_id: str
    approval_id: str
    nonce: str
    workspace_id: str
    workspace_root_hash: str
    patch_sha256: str
    unified_diff: str
    files: tuple[ProposedFileChange, ...]
    confirmation_phrase: str
    operator_session_id: str
    status: ApprovalStatus
    created_at: datetime
    expires_at: datetime
    approved_at: datetime | None = None
    consumed_at: datetime | None = None


class ApprovalRepository(Protocol):
    """Persistence contract for staged approval records and nonces."""

    def save_approval(self, record: ApprovalRecord) -> None:
        """Persist or update an approval record."""
        ...

    def get_approval(self, task_id: str) -> ApprovalRecord | None:
        """Return an approval record by task_id."""
        ...

    def list_approvals(self, limit: int = 50) -> list[ApprovalRecord]:
        """List recent approval records."""
        ...

    def is_nonce_used(self, nonce: str) -> bool:
        """Return True if *nonce* has already been consumed."""
        ...

    def mark_nonce_used(self, nonce: str) -> None:
        """Record *nonce* as consumed."""
        ...
