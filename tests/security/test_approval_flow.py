from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from localagentbridge.application.approval_service import ApprovalService, ApprovalStatus
from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import FileRiskClass
from localagentbridge.domain.errors import PolicyViolationError


def _ws(tmp_path: Path) -> WorkspaceRecord:
    return WorkspaceRecord(workspace_id="ws1", root_path=str(tmp_path), read_only=False)


def test_approval_requires_matching_patch_hash(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text("print('old')\n", encoding="utf-8")
    svc = ApprovalService()
    rec = svc.propose(
        task_id="t1", workspace=_ws(tmp_path), changes=[("hello.py", "print('new')\n")]
    )

    with pytest.raises(PolicyViolationError):
        svc.approve("t1", patch_sha256="deadbeef", confirmation_input=rec.confirmation_phrase)


def test_approval_rejected_when_expired(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text("old\n", encoding="utf-8")
    svc = ApprovalService(default_expiry_minutes=10)
    t0 = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
    rec = svc.propose(
        task_id="t2",
        workspace=_ws(tmp_path),
        changes=[("hello.py", "new\n")],
        now=t0,
    )

    with pytest.raises(PolicyViolationError):
        svc.approve(
            "t2",
            patch_sha256=rec.patch_sha256,
            confirmation_input=rec.confirmation_phrase,
            now=t0 + timedelta(minutes=15),
        )
    assert svc.get("t2").status == ApprovalStatus.EXPIRED


def test_approval_single_use(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text("old\n", encoding="utf-8")
    ws = _ws(tmp_path)
    svc = ApprovalService()
    rec = svc.propose(task_id="t3", workspace=ws, changes=[("hello.py", "new\n")])
    svc.approve("t3", patch_sha256=rec.patch_sha256, confirmation_input=rec.confirmation_phrase)

    consumed, backups = svc.apply_approved("t3", workspace=ws)
    assert consumed.status == ApprovalStatus.CONSUMED
    assert (tmp_path / "hello.py").read_text(encoding="utf-8") == "new\n"
    assert len(backups) == 1

    with pytest.raises(PolicyViolationError):
        svc.apply_approved("t3", workspace=ws)


def test_approval_replay_rejected(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text("old\n", encoding="utf-8")
    ws = _ws(tmp_path)
    svc = ApprovalService()
    rec = svc.propose(task_id="t4", workspace=ws, changes=[("hello.py", "new\n")])
    svc.approve("t4", patch_sha256=rec.patch_sha256, confirmation_input=rec.confirmation_phrase)
    svc.apply_approved("t4", workspace=ws)

    # Simulate re-approving or replaying the consumed record
    with pytest.raises(PolicyViolationError):
        svc.approve("t4", patch_sha256=rec.patch_sha256, confirmation_input=rec.confirmation_phrase)


def test_preimage_change_invalidates_approval(tmp_path: Path) -> None:
    target = tmp_path / "hello.py"
    target.write_text("old\n", encoding="utf-8")
    ws = _ws(tmp_path)
    svc = ApprovalService()
    rec = svc.propose(task_id="t5", workspace=ws, changes=[("hello.py", "new\n")])
    svc.approve("t5", patch_sha256=rec.patch_sha256, confirmation_input=rec.confirmation_phrase)

    target.write_text("modified concurrently!\n", encoding="utf-8")
    with pytest.raises(PolicyViolationError):
        svc.apply_approved("t5", workspace=ws)
    assert svc.get("t5").status == ApprovalStatus.INVALIDATED


def test_non_interactive_approval_refused(tmp_path: Path) -> None:
    (tmp_path / "hello.py").write_text("old\n", encoding="utf-8")
    svc = ApprovalService()
    rec = svc.propose(task_id="t6", workspace=_ws(tmp_path), changes=[("hello.py", "new\n")])

    for bad_input in (None, "", "   ", "WRONG"):
        with pytest.raises(PolicyViolationError):
            svc.approve("t6", patch_sha256=rec.patch_sha256, confirmation_input=bad_input)


@pytest.mark.parametrize(
    "forbidden_path", [".git/config", ".env", ".obsidian/app.json", "id_rsa.key"]
)
def test_r3_file_rejected_at_generation(tmp_path: Path, forbidden_path: str) -> None:
    svc = ApprovalService()
    with pytest.raises(PolicyViolationError):
        svc.propose(task_id="t7", workspace=_ws(tmp_path), changes=[(forbidden_path, "x")])


def test_r2_file_flagged_in_review(tmp_path: Path) -> None:
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")
    svc = ApprovalService()
    rec = svc.propose(
        task_id="t8",
        workspace=_ws(tmp_path),
        changes=[(".github/workflows/ci.yml", "name: CI v2\n")],
    )
    assert rec.files[0].risk_class == FileRiskClass.R2
