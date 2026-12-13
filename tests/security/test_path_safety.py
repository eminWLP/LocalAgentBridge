from __future__ import annotations

import os
from pathlib import Path

import pytest

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import PathSafetyError
from localagentbridge.infrastructure.filesystem.safe_paths import (
    read_safe_text_file,
    validate_relative_path_syntax,
)
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader


def test_traversal_dotdot_denied() -> None:
    with pytest.raises(PathSafetyError) as exc:
        validate_relative_path_syntax("../secret.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_absolute_path_denied_in_mcp_input() -> None:
    with pytest.raises(PathSafetyError) as exc:
        validate_relative_path_syntax("C:\\Windows\\System32\\drivers\\etc\\hosts")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_drive_relative_path_denied() -> None:
    with pytest.raises(PathSafetyError) as exc:
        validate_relative_path_syntax("C:foo.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_unc_path_denied_by_default() -> None:
    with pytest.raises(PathSafetyError) as exc:
        validate_relative_path_syntax("\\\\server\\share\\file.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_device_path_denied() -> None:
    with pytest.raises(PathSafetyError) as exc:
        validate_relative_path_syntax("\\\\.\\PhysicalDrive0")
    assert exc.value.code == ErrorCode.PATH_DENIED


@pytest.mark.parametrize("name", ["CON", "PRN.txt", "AUX", "NUL", "COM1", "LPT9", "COM¹", "LPT²"])
def test_reserved_device_name_denied(name: str) -> None:
    with pytest.raises(PathSafetyError) as exc:
        validate_relative_path_syntax(name)
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_alternate_data_stream_denied() -> None:
    with pytest.raises(PathSafetyError) as exc:
        validate_relative_path_syntax("note.md:hidden")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_env_files_excluded(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("SECRET=1", encoding="utf-8")
    (tmp_path / ".env.local").write_text("SECRET=2", encoding="utf-8")
    for name in (".env", ".env.local"):
        with pytest.raises(PathSafetyError) as exc:
            read_safe_text_file(tmp_path, name)
        assert exc.value.code == ErrorCode.EXCLUSION_DENIED


def test_private_keys_excluded(tmp_path: Path) -> None:
    (tmp_path / "id_rsa").write_text("KEY", encoding="utf-8")
    (tmp_path / "server.pem").write_text("KEY", encoding="utf-8")
    for name in ("id_rsa", "server.pem"):
        with pytest.raises(PathSafetyError) as exc:
            read_safe_text_file(tmp_path, name)
        assert exc.value.code == ErrorCode.EXCLUSION_DENIED


def test_git_and_obsidian_directories_excluded(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]", encoding="utf-8")
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "app.json").write_text("{}", encoding="utf-8")
    for name in (".git/config", ".obsidian/app.json"):
        with pytest.raises(PathSafetyError) as exc:
            read_safe_text_file(tmp_path, name)
        assert exc.value.code == ErrorCode.EXCLUSION_DENIED


def test_hardlink_count_above_one_denied_by_default(tmp_path: Path) -> None:
    original = tmp_path / "a.txt"
    original.write_text("hello", encoding="utf-8")
    link = tmp_path / "b.txt"
    os.link(original, link)
    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(tmp_path, "b.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_hardlink_to_excluded_file_denied(tmp_path: Path) -> None:
    secret = tmp_path / ".env"
    secret.write_text("TOKEN=abc", encoding="utf-8")
    alias = tmp_path / "public.txt"
    os.link(secret, alias)
    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(tmp_path, "public.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_size_and_count_limits_enforced(tmp_path: Path) -> None:
    (tmp_path / "big.txt").write_text("x" * 200, encoding="utf-8")
    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(tmp_path, "big.txt", max_bytes=100)
    assert exc.value.code == ErrorCode.LIMIT_EXCEEDED

    for i in range(5):
        (tmp_path / f"f{i}.txt").write_text("ok", encoding="utf-8")
    reader = LocalWorkspaceReader()
    ws = WorkspaceRecord(workspace_id="w1", root_path=str(tmp_path))
    entries = reader.list_files(ws, max_files=3)
    assert len(entries) == 3


def test_final_path_verified_and_normal_read_succeeds(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("LocalAgentBridge", encoding="utf-8")
    content = read_safe_text_file(tmp_path, "README.md")
    assert content == "LocalAgentBridge"


def test_git_directory_excluded(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(tmp_path, ".git/HEAD")
    assert exc.value.code == ErrorCode.EXCLUSION_DENIED


def test_approval_service_rejects_traversal_target_paths(tmp_path: Path) -> None:
    from localagentbridge.application.approval_service import ApprovalService
    from localagentbridge.infrastructure.filesystem.safe_paths import validate_propose_target_path

    ws = WorkspaceRecord(workspace_id="w1", root_path=str(tmp_path), read_only=False)
    svc = ApprovalService(
        path_validator=lambda root, rel, allow_hl: validate_propose_target_path(
            root, rel, allow_hardlinks=allow_hl
        )
    )
    for bad_rel in ("../outside.txt", "C:\\Windows\\system.ini", "CON", "a.txt:stream"):
        with pytest.raises(PathSafetyError):
            svc.propose(task_id="t-bad", workspace=ws, changes=[(bad_rel, "pwn")])
