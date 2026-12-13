"""System resource monitor (ARCHITECTURE §14). Reports 'unknown' when data is missing."""

from __future__ import annotations

import ctypes
import shutil
import subprocess
import sys
from datetime import UTC, datetime

from localagentbridge.domain.entities import ResourceSnapshot


def collect_resource_snapshot() -> ResourceSnapshot:
    """Collect timestamped RAM/VRAM availability; missing values stay 'unknown'."""
    now = datetime.now(UTC).isoformat()
    ram_free_mb: int | str = _read_windows_free_ram_mb() if sys.platform == "win32" else "unknown"
    vram_free_mb: int | str = _read_nvidia_free_vram_mb()
    return ResourceSnapshot(
        ram_free_mb=ram_free_mb,
        vram_free_mb=vram_free_mb,
        timestamp_utc=now,
    )


def _read_nvidia_free_vram_mb() -> int | str:
    """Probe free NVIDIA GPU VRAM in MiB via nvidia-smi; return 'unknown' if unavailable."""
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return "unknown"
    try:
        proc = subprocess.run(
            [nvidia_smi, "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if proc.returncode != 0:
        return "unknown"
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if not lines:
        return "unknown"
    try:
        return int(float(lines[0]))
    except ValueError:
        return "unknown"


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
