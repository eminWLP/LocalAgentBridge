"""System resource monitor (ARCHITECTURE §14). Reports 'unknown' when data is missing."""

from __future__ import annotations

import ctypes
import sys
from datetime import UTC, datetime

from localagentbridge.domain.entities import ResourceSnapshot


def collect_resource_snapshot() -> ResourceSnapshot:
    """Collect timestamped RAM/VRAM availability; missing values stay 'unknown'."""
    now = datetime.now(UTC).isoformat()
    ram_free_mb: int | str = _read_windows_free_ram_mb() if sys.platform == "win32" else "unknown"
    return ResourceSnapshot(
        ram_free_mb=ram_free_mb,
        vram_free_mb="unknown",
        timestamp_utc=now,
    )


def _read_windows_free_ram_mb() -> int | str:
    class _MemoryStatusEx(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(_MemoryStatusEx)
    try:
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        if not ok:
            return "unknown"
        return int(status.ullAvailPhys // (1024 * 1024))
    except OSError:
        return "unknown"
