"""Windows file identity, reparse-point, and final-path helpers (ADR-007)."""

from __future__ import annotations

import ctypes
import os
import stat
import sys
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF


@dataclass(frozen=True, slots=True)
class FileIdentity:
    """Stable file identity (volume serial + file index + hard-link count)."""

    volume_serial: int
    file_index: int
    link_count: int


def is_reparse_point(path: Path) -> bool:
    """Return True if *path* is a symlink, junction, or Windows reparse point."""
    if sys.platform == "win32":
        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        if attrs == INVALID_FILE_ATTRIBUTES:
            return False
        return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode)


def get_canonical_long_path(path: Path) -> Path:
    """Resolve 8.3 short names to canonical long names without resolving symlinks."""
    raw = os.path.abspath(str(path))
    if sys.platform == "win32":
        buf_len = ctypes.windll.kernel32.GetLongPathNameW(raw, None, 0)
        if buf_len > 0:
            buf = ctypes.create_unicode_buffer(buf_len)
            copied = ctypes.windll.kernel32.GetLongPathNameW(raw, buf, buf_len)
            if copied > 0:
                return Path(buf.value)
    return Path(raw)


def get_file_identity(path: Path) -> FileIdentity:
    """Read volume serial, file index, and link count for *path*."""
    st = os.lstat(path)
    return FileIdentity(
        volume_serial=int(st.st_dev),
        file_index=int(st.st_ino),
        link_count=int(st.st_nlink),
    )


def get_handle_identity(fd: int) -> FileIdentity:
    """Read file identity from an open file descriptor."""
    if sys.platform == "win32":
        import msvcrt

        class _ByHandleFileInformation(ctypes.Structure):
            _fields_ = [
                ("dwFileAttributes", wintypes.DWORD),
                ("ftCreationTime", wintypes.FILETIME),
                ("ftLastAccessTime", wintypes.FILETIME),
                ("ftLastWriteTime", wintypes.FILETIME),
                ("dwVolumeSerialNumber", wintypes.DWORD),
                ("nFileSizeHigh", wintypes.DWORD),
                ("nFileSizeLow", wintypes.DWORD),
                ("nNumberOfLinks", wintypes.DWORD),
                ("nFileIndexHigh", wintypes.DWORD),
                ("nFileIndexLow", wintypes.DWORD),
            ]

        handle = msvcrt.get_osfhandle(fd)
        info = _ByHandleFileInformation()
        ok = ctypes.windll.kernel32.GetFileInformationByHandle(handle, ctypes.byref(info))
        if ok:
            file_index = (int(info.nFileIndexHigh) << 32) | int(info.nFileIndexLow)
            return FileIdentity(
                volume_serial=int(info.dwVolumeSerialNumber),
                file_index=file_index,
                link_count=int(info.nNumberOfLinks),
            )

    st = os.fstat(fd)
    return FileIdentity(
        volume_serial=int(st.st_dev),
        file_index=int(st.st_ino),
        link_count=int(st.st_nlink),
    )


def get_final_path_from_fd(fd: int) -> Path:
    """Resolve the OS final path from an open file descriptor (TOCTOU defense)."""
    if sys.platform == "win32":
        import msvcrt

        handle = msvcrt.get_osfhandle(fd)
        buf_len = ctypes.windll.kernel32.GetFinalPathNameByHandleW(handle, None, 0, 0)
        if buf_len > 0:
            buf = ctypes.create_unicode_buffer(buf_len)
            copied = ctypes.windll.kernel32.GetFinalPathNameByHandleW(handle, buf, buf_len, 0)
            if copied > 0:
                resolved = buf.value
                if resolved.startswith("\\\\?\\UNC\\"):
                    resolved = "\\\\" + resolved[8:]
                elif resolved.startswith("\\\\?\\"):
                    resolved = resolved[4:]
                return Path(resolved)
    return Path(os.path.realpath(f"/proc/self/fd/{fd}"))
