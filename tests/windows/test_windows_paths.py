from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path

import pytest

from localagentbridge.domain.entities import WorkspaceRecord
from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import PathSafetyError
from localagentbridge.infrastructure.filesystem.safe_paths import read_safe_text_file
from localagentbridge.infrastructure.filesystem.workspace_reader import LocalWorkspaceReader

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows-only path tests")


def _try_symlink_or_skip(link_path: Path, target: Path, *, target_is_directory: bool) -> None:
    try:
        os.symlink(target, link_path, target_is_directory=target_is_directory)
    except OSError as exc:
        pytest.skip(f"Symlink creation requires Developer Mode or privilege on Windows: {exc}")


def _make_junction(junction_path: Path, target: Path) -> None:
    proc = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction_path), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        pytest.skip(f"Junction creation failed: {proc.stderr.strip()}")


def test_symlink_escape_denied(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("SECRET_OUTSIDE", encoding="utf-8")

    link = ws / "escape.txt"
    _try_symlink_or_skip(link, outside, target_is_directory=False)

    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(ws, "escape.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_junction_escape_denied(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()
    (outside_dir / "data.txt").write_text("OUTSIDE", encoding="utf-8")

    junction = ws / "junc"
    _make_junction(junction, outside_dir)

    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(ws, "junc/data.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_reparse_point_in_component_denied(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    real_sub = tmp_path / "real_sub"
    real_sub.mkdir()
    (real_sub / "nested").mkdir()
    (real_sub / "nested" / "file.txt").write_text("data", encoding="utf-8")

    junction = ws / "mid"
    _make_junction(junction, real_sub)

    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(ws, "mid/nested/file.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED


def test_short_name_excluded_case_insensitive(tmp_path: Path) -> None:
    secret = tmp_path / "credentials.json"
    secret.write_text('{"api_key": "123"}', encoding="utf-8")

    buf = ctypes.create_unicode_buffer(1024)
    length = ctypes.windll.kernel32.GetShortPathNameW(str(secret), buf, len(buf))
    if length == 0:
        pytest.skip("8.3 short name generation is disabled on this NTFS volume.")

    short_name = Path(buf.value).name
    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(tmp_path, short_name.upper())
    assert exc.value.code == ErrorCode.EXCLUSION_DENIED


def test_recursive_listing_does_not_follow_links(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "normal.txt").write_text("ok", encoding="utf-8")

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "hidden.txt").write_text("do not list", encoding="utf-8")

    _make_junction(ws / "linked_dir", outside)
    reader = LocalWorkspaceReader()
    entries = reader.list_files(WorkspaceRecord(workspace_id="w1", root_path=str(ws)))
    assert [e.relative_path for e in entries] == ["normal.txt"]


def test_final_path_verified_after_open(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "readme.txt").write_text("hello", encoding="utf-8")
    outside = tmp_path.parent / "escaped.txt"

    monkeypatch.setattr(
        "localagentbridge.infrastructure.filesystem.safe_paths.get_final_path_from_fd",
        lambda _fd: outside,
    )
    with pytest.raises(PathSafetyError) as exc:
        read_safe_text_file(tmp_path, "readme.txt")
    assert exc.value.code == ErrorCode.PATH_DENIED
