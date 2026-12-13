"""Patch proposal, staging, approval state machine, and atomic apply (ADR-004 & SECURITY §4)."""

from __future__ import annotations

import difflib
import hashlib
import json
import logging
import os
import re
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode, FileRiskClass
from localagentbridge.domain.errors import LABError, PathSafetyError, PolicyViolationError
from localagentbridge.domain.policies import classify_file_risk
from localagentbridge.ports.approval_repository import (
    ApprovalRecord,
    ApprovalRepository,
    ApprovalStatus,
    ProposedFileChange,
)
from localagentbridge.ports.workspace import TargetPathValidator

__all__ = [
    "ApprovalRecord",
    "ApprovalService",
    "ApprovalStatus",
    "ProposedFileChange",
    "build_unified_diff",
    "parse_proposed_file_blocks",
    "sha256_text",
]

_AUDIT_LOGGER = logging.getLogger("localagentbridge.audit")

_PROPOSE_BLOCK_RE = re.compile(
    r"<<<FILE:\s*(?P<path>[^\r\n>]+?)>>>\r?\n(?P<body>.*?)<<<END_FILE>>>",
    re.DOTALL,
)
_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
        *(f"COM{s}" for s in ("¹", "²", "³")),
        *(f"LPT{s}" for s in ("¹", "²", "³")),
    }
)


def parse_proposed_file_blocks(model_output: str) -> list[tuple[str, str]]:
    """Parse structured `<<<FILE: rel_path>>> ... <<<END_FILE>>>` blocks from model output."""
    return [
        (m.group("path").strip(), m.group("body"))
        for m in _PROPOSE_BLOCK_RE.finditer(model_output)
        if m.group("path").strip()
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


def _fallback_validate_target(
    workspace_root: Path,
    relative_path: str,
    allow_hardlinks: bool,
) -> tuple[Path, str]:
    """Syntax + containment fallback when no OS validator is injected."""
    _ = allow_hardlinks
    raw = relative_path.strip()
    if (
        not raw
        or "\x00" in raw
        or raw.startswith(("\\\\", "/", "\\"))
        or re.match(r"^[A-Za-z]:", raw)
    ):
        raise PathSafetyError(ErrorCode.PATH_DENIED, f"Unsafe target path denied: {raw!r}")
    parts = raw.replace("\\", "/").split("/")
    for part in parts:
        if part in {"", ".", ".."}:
            if part == "..":
                raise PathSafetyError(ErrorCode.PATH_DENIED, f"Traversal '..' denied: {raw!r}")
            continue
        if (
            ":" in part
            or part.endswith((" ", "."))
            or part.split(".", 1)[0].upper() in _RESERVED_NAMES
        ):
            raise PathSafetyError(ErrorCode.PATH_DENIED, f"Unsafe path component: {part!r}")
    normalized = "/".join(p for p in parts if p not in {"", "."})
    if not normalized:
        raise PathSafetyError(ErrorCode.PATH_DENIED, "Target path must not be empty.")
    root_resolved = workspace_root.resolve()
    target = (root_resolved / normalized).resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise PathSafetyError(
            ErrorCode.PATH_DENIED, f"Target escapes workspace root: {raw!r}"
        ) from exc
    if target.is_symlink():
        raise PathSafetyError(ErrorCode.PATH_DENIED, f"Symlink target denied: {raw!r}")
    return target, normalized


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
        path_validator: TargetPathValidator | None = None,
        staging_dir: Path | None = None,
    ) -> None:
        if not 5 <= default_expiry_minutes <= 60:
            raise ValueError("Approval expiry must be between 5 and 60 minutes.")
        self._default_expiry_minutes = default_expiry_minutes
        self._repo: ApprovalRepository = repository or InMemoryApprovalRepository()
        self._validate_path: TargetPathValidator = path_validator or _fallback_validate_target
        self._staging_dir = staging_dir

    def _write_staging_artifact(self, record: ApprovalRecord) -> None:
        if self._staging_dir is None:
            return
        self._staging_dir.mkdir(parents=True, exist_ok=True)
        artifact = self._staging_dir / f"{record.task_id}.json"
        payload = {
            "task_id": record.task_id,
            "approval_id": record.approval_id,
            "workspace_id": record.workspace_id,
            "patch_sha256": record.patch_sha256,
            "status": record.status.value,
            "created_at": record.created_at.isoformat(),
            "expires_at": record.expires_at.isoformat(),
            "unified_diff": record.unified_diff,
        }
        artifact.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def prune_expired_staging(
        self,
        *,
        retention_days: int = 7,
        now: datetime | None = None,
    ) -> int:
        """Delete staging artifacts older than *retention_days* (PRD §7 D9)."""
        if self._staging_dir is None or not self._staging_dir.exists():
            return 0
        cutoff = (now or datetime.now(UTC)) - timedelta(days=retention_days)
        removed = 0
        for item in self._staging_dir.glob("*.json"):
            mtime = datetime.fromtimestamp(item.stat().st_mtime, tz=UTC)
            if mtime < cutoff:
                item.unlink(missing_ok=True)
                removed += 1
        return removed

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
        """Stage proposed changes, validate target paths (ADR-007), and reject R3 files."""
        current_time = now or datetime.now(UTC)
        ttl = expiry_minutes if expiry_minutes is not None else self._default_expiry_minutes
        root = Path(workspace.root_path)

        staged_files: list[ProposedFileChange] = []
        diff_chunks: list[str] = []

        for rel_path, new_content in changes:
            target, canonical_rel = self._validate_path(
                root,
                rel_path,
                workspace.allow_hardlinks,
            )
            risk = classify_file_risk(canonical_rel)
            if risk == FileRiskClass.R3:
                raise PolicyViolationError(
                    ErrorCode.PERMISSION_DENIED,
                    f"R3 file {canonical_rel!r} is forbidden and rejected at proposal generation.",
                )
            original = target.read_text(encoding="utf-8") if target.exists() else ""
            preimage = sha256_text(original)
            staged_files.append(
                ProposedFileChange(
                    relative_path=canonical_rel,
                    risk_class=risk,
                    preimage_sha256=preimage,
                    proposed_content=new_content,
                )
            )
            diff_chunks.append(build_unified_diff(canonical_rel, original, new_content))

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
        self._write_staging_artifact(record)
        _AUDIT_LOGGER.info(
            "approval.propose task_id=%s workspace_id=%s files=%d patch_sha256=%s",
            record.task_id,
            record.workspace_id,
            len(record.files),
            record.patch_sha256[:12],
        )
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
        self._write_staging_artifact(approved)
        _AUDIT_LOGGER.info(
            "approval.approve task_id=%s patch_sha256=%s",
            approved.task_id,
            approved.patch_sha256[:12],
        )
        return approved

    def reject(self, task_id: str) -> ApprovalRecord:
        rec = self.get(task_id)
        rejected = replace(rec, status=ApprovalStatus.REJECTED)
        self._repo.save_approval(rejected)
        self._write_staging_artifact(rejected)
        _AUDIT_LOGGER.info("approval.reject task_id=%s", rejected.task_id)
        return rejected

    def apply_approved(
        self,
        task_id: str,
        *,
        workspace: WorkspaceRecord,
        now: datetime | None = None,
    ) -> tuple[ApprovalRecord, list[Path]]:
        """Verify approval, paths (ADR-007), nonce, patch hash, and preimages; apply atomically."""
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
        validated_targets: list[tuple[Path, ProposedFileChange]] = []
        for item in rec.files:
            target, canonical_rel = self._validate_path(
                root,
                item.relative_path,
                workspace.allow_hardlinks,
            )
            if classify_file_risk(canonical_rel) == FileRiskClass.R3:
                self._repo.save_approval(replace(rec, status=ApprovalStatus.INVALIDATED))
                raise PolicyViolationError(
                    ErrorCode.PERMISSION_DENIED,
                    f"R3 file {canonical_rel!r} cannot be applied.",
                )
            current_text = target.read_text(encoding="utf-8") if target.exists() else ""
            if sha256_text(current_text) != item.preimage_sha256:
                self._repo.save_approval(replace(rec, status=ApprovalStatus.INVALIDATED))
                raise PolicyViolationError(
                    ErrorCode.PERMISSION_DENIED,
                    f"Preimage changed on disk for {item.relative_path!r}; new approval required.",
                )
            validated_targets.append((target, item))

        backups: list[Path] = []
        for target, item in validated_targets:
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
        self._write_staging_artifact(consumed)
        _AUDIT_LOGGER.info(
            "approval.apply task_id=%s files=%d backups=%d",
            consumed.task_id,
            len(validated_targets),
            len(backups),
        )
        return consumed, backups
