"""Hardened Git CLI adapter (ADR-006 & SECURITY §11)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from localagentbridge.domain.enums import ErrorCode
from localagentbridge.domain.errors import LABError, PolicyViolationError

_ALLOWED_READ_ONLY_SUBCOMMANDS = frozenset({"status", "diff", "log", "rev-parse"})


def _current_owner_matches(repo_root: Path) -> bool:
    """Verify repository directory ownership matches the current OS user."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        advapi32.GetNamedSecurityInfoW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
        advapi32.OpenProcessToken.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.HANDLE),
        ]
        advapi32.OpenProcessToken.restype = wintypes.BOOL
        advapi32.GetTokenInformation.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        advapi32.GetTokenInformation.restype = wintypes.BOOL
        advapi32.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        advapi32.EqualSid.restype = wintypes.BOOL
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]

        owner_sid = ctypes.c_void_p()
        sd = ctypes.c_void_p()
        rc = advapi32.GetNamedSecurityInfoW(
            str(repo_root),
            1,  # SE_FILE_OBJECT
            0x00000001,  # OWNER_SECURITY_INFORMATION
            ctypes.byref(owner_sid),
            None,
            None,
            None,
            ctypes.byref(sd),
        )
        if rc != 0:
            return False
        try:
            token = wintypes.HANDLE()
            if not advapi32.OpenProcessToken(
                kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)
            ):
                return False
            try:
                needed = wintypes.DWORD(0)
                advapi32.GetTokenInformation(token, 1, None, 0, ctypes.byref(needed))
                buf = ctypes.create_string_buffer(needed.value)
                if not advapi32.GetTokenInformation(token, 1, buf, needed, ctypes.byref(needed)):
                    return False
                user_sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p)).contents
                if advapi32.EqualSid(owner_sid, user_sid):
                    return True

                # Elevated Windows admins (e.g. CI runners) create files owned by
                # a group in TokenGroups carrying SE_GROUP_OWNER (0x00000008).
                class _SidAndAttributes(ctypes.Structure):
                    _fields_ = [
                        ("Sid", ctypes.c_void_p),
                        ("Attributes", wintypes.DWORD),
                    ]

                groups_needed = wintypes.DWORD(0)
                advapi32.GetTokenInformation(token, 2, None, 0, ctypes.byref(groups_needed))
                if groups_needed.value == 0:
                    return False
                gbuf = ctypes.create_string_buffer(groups_needed.value)
                if not advapi32.GetTokenInformation(
                    token, 2, gbuf, groups_needed, ctypes.byref(groups_needed)
                ):
                    return False
                group_count = ctypes.cast(gbuf, ctypes.POINTER(wintypes.DWORD)).contents.value
                # TOKEN_GROUPS aligns the SID_AND_ATTRIBUTES array to pointer size on x64
                arr_offset = ctypes.sizeof(ctypes.c_void_p)
                arr_type = _SidAndAttributes * group_count
                groups = arr_type.from_buffer(gbuf, arr_offset)
                se_group_owner = 0x00000008
                for entry in groups:
                    if (entry.Attributes & se_group_owner) and advapi32.EqualSid(
                        owner_sid, entry.Sid
                    ):
                        return True
                return False
            finally:
                kernel32.CloseHandle(token)
        finally:
            kernel32.LocalFree(sd)
    return repo_root.stat().st_uid == os.geteuid()


class HardenedGitClient:
    """Executes bounded, read-only Git commands with config injection defenses."""

    def __init__(self, *, enabled: bool = False) -> None:
        self._enabled = enabled

    @property
    def enabled(self) -> bool:
        return self._enabled

    def build_hardened_command(self, subcommand: str, extra_args: list[str]) -> list[str]:
        """Construct argument array enforcing ADR-006 flags."""
        if subcommand not in _ALLOWED_READ_ONLY_SUBCOMMANDS:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Git subcommand {subcommand!r} is not allowed in read-only MVP.",
            )
        cmd = [
            "git",
            "--no-optional-locks",
            "-c",
            "core.fsmonitor=false",
            subcommand,
        ]
        if subcommand in {"diff", "log"}:
            cmd.extend(["--no-ext-diff", "--no-textconv"])
        cmd.extend(extra_args)
        return cmd

    def run_read_only(
        self,
        repo_root: Path,
        subcommand: str,
        extra_args: list[str] | None = None,
        *,
        owner_checker: Callable[[Path], bool] | None = None,
        timeout_seconds: float = 10.0,
    ) -> str:
        """Execute a read-only Git command when enabled and ownership-verified."""
        if not self._enabled:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                "Git integration is disabled by default (ADR-006).",
            )

        resolved = repo_root.resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise LABError(ErrorCode.NOT_FOUND, f"Repository root not found: {resolved}")

        is_owner = (
            owner_checker(resolved)
            if owner_checker is not None
            else _current_owner_matches(resolved)
        )
        if not is_owner:
            raise PolicyViolationError(
                ErrorCode.PERMISSION_DENIED,
                f"Refusing foreign-owned repository: {resolved}",
            )

        cmd = self.build_hardened_command(subcommand, list(extra_args or []))
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False) as empty_cfg:
            empty_cfg_path = Path(empty_cfg.name)

        try:
            env = {
                "PATH": os.environ.get("PATH", ""),
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "TEMP": os.environ.get("TEMP", ""),
                "TMP": os.environ.get("TMP", ""),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": str(empty_cfg_path),
                "GIT_TERMINAL_PROMPT": "0",
            }
            proc = subprocess.run(
                cmd,
                cwd=str(resolved),
                env=env,
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            if proc.returncode != 0:
                raise LABError(
                    ErrorCode.HTTP_ERROR,
                    f"Git command failed ({proc.returncode}): {proc.stderr.strip()}",
                )
            return proc.stdout
        finally:
            empty_cfg_path.unlink(missing_ok=True)
