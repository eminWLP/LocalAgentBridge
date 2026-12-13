from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import PolicyViolationError
from localagentbridge.infrastructure.git.git_cli import HardenedGitClient

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows Git hardening tests")


def _init_repo_with_marker(tmp_path: Path, config_block: str) -> tuple[Path, Path]:
    if shutil.which("git") is None:
        pytest.skip("git executable not installed")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=str(repo),
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=str(repo),
        check=True,
        capture_output=True,
    )
    f = repo / "sample.txt"
    f.write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "sample.txt"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(repo), check=True, capture_output=True)
    f.write_text("v2\n", encoding="utf-8")

    marker = tmp_path / "marker.txt"
    cfg_path = repo / ".git" / "config"
    cfg_path.write_text(
        cfg_path.read_text(encoding="utf-8") + "\n" + config_block.format(marker=marker.as_posix()),
        encoding="utf-8",
    )
    return repo, marker


def test_git_not_used_when_disabled(tmp_path: Path) -> None:
    client = HardenedGitClient(enabled=False)
    with pytest.raises(PolicyViolationError) as exc:
        client.run_read_only(tmp_path, "status")
    assert exc.value.code == ErrorCode.PERMISSION_DENIED


def test_git_refuses_foreign_owned_repository(tmp_path: Path) -> None:
    client = HardenedGitClient(enabled=True)
    with pytest.raises(PolicyViolationError) as exc:
        client.run_read_only(tmp_path, "status", owner_checker=lambda _p: False)
    assert exc.value.code == ErrorCode.PERMISSION_DENIED


def test_git_fsmonitor_config_not_executed(tmp_path: Path) -> None:
    repo, marker = _init_repo_with_marker(
        tmp_path,
        '[core]\n\tfsmonitor = cmd /c echo ran > "{marker}"\n',
    )
    client = HardenedGitClient(enabled=True)
    out = client.run_read_only(repo, "status", ["--short"])
    assert "sample.txt" in out
    assert not marker.exists()


def test_git_external_diff_not_executed(tmp_path: Path) -> None:
    repo, marker = _init_repo_with_marker(
        tmp_path,
        '[diff]\n\texternal = cmd /c echo ran > "{marker}"\n',
    )
    client = HardenedGitClient(enabled=True)
    out = client.run_read_only(repo, "diff")
    assert "sample.txt" in out
    assert not marker.exists()


def test_git_textconv_not_executed(tmp_path: Path) -> None:
    repo, marker = _init_repo_with_marker(
        tmp_path,
        '[diff "evil"]\n\ttextconv = cmd /c echo ran > "{marker}"\n',
    )
    (repo / ".gitattributes").write_text("*.txt diff=evil\n", encoding="utf-8")
    client = HardenedGitClient(enabled=True)
    out = client.run_read_only(repo, "diff")
    assert "sample.txt" in out
    assert not marker.exists()
