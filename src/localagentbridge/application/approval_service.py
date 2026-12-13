"""Patch proposal, approval state machine, and atomic apply (ADR-004 & SECURITY §4)."""

from __future__ import annotations

import difflib
import hashlib
import os
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode, FileRiskClass
from localagentbridge.domain.errors import LABError, PolicyViolationError
from localagentbridge.domain.policies import classify_file_risk
from localagentbridge.ports.approval_repository import (
    ApprovalRecord,
    ApprovalRepository,
    ApprovalStatus,
    ProposedFileChange,
)

__all__ = [
    "ApprovalRecord",
    "ApprovalService",
    "ApprovalStatus",
    "ProposedFileChange",
    "build_unified_diff",
    "sha256_text",
]


def sha256_text(text: str) -> str:
    """Return lowercase hex SHA-256 digest of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_unified_diff(
    relative_path: str,
    original_text: str,
    proposed_text: str,
) -> str:
    """Generate unified diff using LAB's own difflib generator."""
    lines = difflib.unified_diff(
        original_text.splitlines(keepends=True),
        proposed_text.splitlines(keepends=True),
        fromfile=f"a/{relative_path}",
        tofile=f"b/{relative_path}",
    )
    return "".join(lines)


class InMemoryApprovalRepository:
    """Default in-memory ApprovalRepository when SQLite is not provided."""

    def __init__(self) -> None:
        self._records: dict[str, ApprovalRecord] = {}
        self._used_nonces: set[str] = set()

    def save_approval(self, record: ApprovalRecord) -> None:
        self._records[record.task_id] = record

    def get_approval(self, task_id: str) -> ApprovalRecord | None:
        return self._records.get(task_id)

    def list_approvals(self, limit: int = 50) -> list[ApprovalRecord]:
        return list(reversed(list(self._records.values())))[:limit]

    def is_nonce_used(self, nonce: str) -> bool:
        return nonce in self._used_nonces

    def mark_nonce_used(self, nonce: str) -> None:
        self._used_nonces.add(nonce)


class ApprovalService:
    """Local-only approval and atomic apply service (never exposed via MCP)."""

    def __init__(
        self,
        *,
        default_expiry_minutes: int = 30,
        repository: ApprovalRepository | None = None,
    ) -> None:
        if not 5 <= default_expiry_minutes <= 60:
            raise ValueError("Approval expiry must be between 5 and 60 minutes.")
        self._default_expiry_minutes = default_expiry_minutes
        self._repo: ApprovalRepository = repository or InMemoryApprovalRepository()

    def propose(
        self,
        *,
        task_id: str,
        workspace: WorkspaceRecord,
        changes: list[tuple[str, str]],
        operator_session_id: str = "local-cli",
        now: datetime | None = None,
        expiry_minutes: int | None = None,
    ) -> ApprovalRecord:
        """Stage proposed changes, compute preimage/patch hashes, and reject R3 files."""
        current_time = now or datetime.now(UTC)
        ttl = expiry_minutes if expiry_minutes is not None else self._default_expiry_minutes
        root = Path(workspace.root_path)

        staged_files: list[ProposedFileChange] = []
        diff_chunks: list[str] = []

        for rel_path, new_content in changes:
            risk = classify_file_risk(rel_path)
            if risk == FileRiskClass.R3:
                raise PolicyViolationError(
                    ErrorCode.PERMISSION_DENIED,
                    f"R3 file {rel_path!r} is forbidden and rejected at proposal generation.",
                )
            target = root / rel_path
            original = target.read_text(encoding="utf-8") if target.exists() else ""
            preimage = sha256_text(original)
            staged_files.append(
                ProposedFileChange(
                    relative_path=rel_path,
                    risk_class=risk,
                    preimage_sha256=preimage,
                    proposed_content=new_content,
                )
            )
            diff_chunks.append(build_unified_diff(rel_path, original, new_content))

        unified_diff = "".join(diff_chunks)
        patch_hash = sha256_text(unified_diff)
        approval_id = uuid.uuid4().hex[:12]
        nonce = uuid.uuid4().hex
        phrase = f"APPLY-{patch_hash[:8].upper()}"

        record = ApprovalRecord(
            task_id=task_id,
            approval_id=approval_id,
            nonce=nonce,
            workspace_id=workspace.workspace_id,
            workspace_root_hash=sha256_text(str(root)),
            patch_sha256=patch_hash,
            unified_diff=unified_diff,
            files=tuple(staged_files),
            confirmation_phrase=phrase,
            operator_session_id=operator_session_id,
            status=ApprovalStatus.PENDING,
            created_at=current_time,
            expires_at=current_time + timedelta(minutes=ttl),
        )
        self._repo.save_approval(record)
        return record

    def get(self, task_id: str) -> ApprovalRecord:
        rec = self._repo.get_approval(task_id)
        if rec is None:
            raise LABError(ErrorCode.NOT_FOUND, f"No proposal for task {task_id!r}.")
        return rec

    def find(self, task_id: str) -> ApprovalRecord | None:
        return self._repo.get_approval(task_id)

    def list_proposals(self, limit: int = 50) -> list[ApprovalRecord]:
        return self._repo.list_approvals(limit=limit)

    def approve(
        self,
        task_id: str,
        *,
        patch_sha256: str,
        confirmation_input: str | None,
        now: datetime | None = None,
    ) -> ApprovalRecord:
        """Approve a PENDING proposal with hash match and interactive confirmation phrase."""
        current_time = now or datetime.now(UTC)
        rec = self.get(task_id)

        if rec.status != ApprovalStatus.PENDING:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Cannot approve proposal in state {rec.status.value}.",
            )
        if current_time >= rec.expires_at:
            expired = replace(rec, status=ApprovalStatus.EXPIRED)
            self._repo.save_approval(expired)
            raise PolicyViolationError(ErrorCode.PERMISSION_DENIED, "Approval has expired.")
        if patch_sha256 != rec.patch_sha256:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                "Patch SHA-256 mismatch; approval refused.",
            )
        if not confirmation_input or confirmation_input.strip() != rec.confirmation_phrase:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                "Interactive confirmation phrase missing or incorrect.",
            )

        approved = replace(
            rec,
            status=ApprovalStatus.APPROVED,
            approved_at=current_time,
        )
        self._repo.save_approval(approved)
        return approved

    def reject(self, task_id: str) -> ApprovalRecord:
        rec = self.get(task_id)
        rejected = replace(rec, status=ApprovalStatus.REJECTED)
        self._repo.save_approval(rejected)
        return rejected

    def apply_approved(
        self,
        task_id: str,
        *,
        workspace: WorkspaceRecord,
        now: datetime | None = None,
    ) -> tuple[ApprovalRecord, list[Path]]:
        """Verify approval, nonce, patch hash, and preimages; then write atomically with backup."""
        current_time = now or datetime.now(UTC)
        rec = self.get(task_id)

        if rec.status != ApprovalStatus.APPROVED:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Proposal must be APPROVED before apply (got {rec.status.value}).",
            )
        if current_time >= rec.expires_at:
            self._repo.save_approval(replace(rec, status=ApprovalStatus.EXPIRED))
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                "Approval expired before apply.",
            )
        if self._repo.is_nonce_used(rec.nonce):
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                "Approval nonce replay rejected.",
            )
        if sha256_text(rec.unified_diff) != rec.patch_sha256:
            self._repo.save_approval(replace(rec, status=ApprovalStatus.INVALIDATED))
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                "Patch hash mismatch on apply.",
            )

        root = Path(workspace.root_path)
        for item in rec.files:
            target = root / item.relative_path
            current_text = target.read_text(encoding="utf-8") if target.exists() else ""
            if sha256_text(current_text) != item.preimage_sha256:
                self._repo.save_approval(replace(rec, status=ApprovalStatus.INVALIDATED))
                raise PolicyViolationError(
                    ErrorCode.PERMISSION_DENIED,
                    f"Preimage changed on disk for {item.relative_path!r}; new approval required.",
                )

        backups: list[Path] = []
        for item in rec.files:
            target = root / item.relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                backup_path = target.with_suffix(target.suffix + ".bak")
                backup_path.write_bytes(target.read_bytes())
                backups.append(backup_path)
            tmp_path = target.with_suffix(target.suffix + ".tmp")
            tmp_path.write_text(item.proposed_content, encoding="utf-8")
            os.replace(tmp_path, target)

        self._repo.mark_nonce_used(rec.nonce)
        consumed = replace(rec, status=ApprovalStatus.CONSUMED, consumed_at=current_time)
        self._repo.save_approval(consumed)
        return consumed, backups
