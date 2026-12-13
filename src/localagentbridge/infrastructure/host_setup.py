"""Safe, idempotent MCP host configurator for Google Antigravity and OpenAI Codex."""

from __future__ import annotations

import json
import re
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

_CODEX_SECTION_RE = re.compile(r"(?ms)^\[mcp_servers\.localagentbridge\]\s*\n.*?(?=^\[|\Z)")

_ANTIGRAVITY_SKILL_MD = """---
name: localagentbridge
description: >
  Use LocalAgentBridge (LAB) MCP tools automatically to offload local log diagnostics,
  Obsidian Second Brain Graph-RAG Q&A, bounded workspace inspection, and local qwen3:8b tasks.
---

# LocalAgentBridge (LAB) Host Efficiency Skill

When `localagentbridge` MCP tools are available, use them proactively:

1. **System & Models First:** Call `lab_system_status` and `lab_list_models`
   to verify local Ollama (`qwen3:8b`) health and free RAM/VRAM.
2. **Bounded Inspection:** Call `lab_inspect_workspace` on registered workspaces
   or Obsidian vaults to inspect files, tags, and link graphs cleanly.
3. **Local Log Diagnostics:** Call `lab_analyze_logs` before reading large logs —
   it runs severity clustering, secret redaction, and optional local LLM summary.
4. **Second Brain & Local Offloading:** Call `lab_delegate_task` on registered
   Obsidian vaults or workspaces using free `qwen3:8b` Graph-RAG.
5. **Safe Change Staging:** Pass `category_hint="LOCAL_PROPOSE_CHANGE"` and inspect
   patches via `lab_get_proposed_diff` (approval remains CLI/Desktop-only).
"""


def default_lab_executable() -> str:
    """Resolve the current environment's lab executable path."""
    exe_dir = Path(sys.executable).resolve().parent
    candidate = exe_dir / ("lab.exe" if sys.platform == "win32" else "lab")
    if candidate.exists():
        return str(candidate)
    found = shutil.which("lab")
    return found or str(candidate)


def antigravity_config_path() -> Path:
    return Path.home() / ".gemini" / "antigravity" / "mcp_config.json"


def codex_config_path() -> Path:
    return Path.home() / ".codex" / "config.toml"


def antigravity_skill_path() -> Path:
    return Path.home() / ".gemini" / "config" / "skills" / "localagentbridge" / "SKILL.md"


def _backup_if_exists(path: Path) -> Path | None:
    if not path.exists():
        return None
    backup = path.with_name(path.name + ".bak")
    shutil.copy2(path, backup)
    return backup


def install_antigravity_mcp(
    executable_path: str | None = None,
    *,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Safely register localagentbridge in Antigravity mcp_config.json."""
    target = config_path or antigravity_config_path()
    cmd = executable_path or default_lab_executable()
    target.parent.mkdir(parents=True, exist_ok=True)
    backup = _backup_if_exists(target)

    data: dict[str, Any] = {}
    if target.exists():
        raw = target.read_text(encoding="utf-8").strip()
        if raw:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                data = loaded

    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers

    servers["localagentbridge"] = {
        "command": cmd,
        "args": ["mcp-serve"],
    }
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "host": "antigravity",
        "config_path": str(target),
        "backup_path": str(backup) if backup else None,
        "command": cmd,
        "installed": True,
    }


def install_codex_mcp(
    executable_path: str | None = None,
    *,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Safely register [mcp_servers.localagentbridge] in Codex config.toml."""
    target = config_path or codex_config_path()
    cmd = executable_path or default_lab_executable()
    target.parent.mkdir(parents=True, exist_ok=True)
    backup = _backup_if_exists(target)

    existing = target.read_text(encoding="utf-8") if target.exists() else ""
    escaped_cmd = cmd.replace("\\", "\\\\").replace('"', '\\"')
    section = f'[mcp_servers.localagentbridge]\ncommand = "{escaped_cmd}"\nargs = ["mcp-serve"]\n'
    if _CODEX_SECTION_RE.search(existing):
        updated = _CODEX_SECTION_RE.sub(section + "\n", existing).rstrip() + "\n"
    else:
        sep = "\n\n" if existing.strip() else ""
        updated = existing.rstrip() + sep + section

    # Validate TOML syntax before persisting
    tomllib.loads(updated)
    target.write_text(updated, encoding="utf-8")
    return {
        "host": "codex",
        "config_path": str(target),
        "backup_path": str(backup) if backup else None,
        "command": cmd,
        "installed": True,
    }


def install_antigravity_skill(*, skill_path: Path | None = None) -> dict[str, Any]:
    """Write the Antigravity LocalAgentBridge efficiency SKILL.md."""
    target = skill_path or antigravity_skill_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_ANTIGRAVITY_SKILL_MD, encoding="utf-8")
    return {"skill_path": str(target), "installed": True}


def uninstall_host_configs(
    *,
    target: str = "all",
    antigravity_path: Path | None = None,
    codex_path: Path | None = None,
    skill_path: Path | None = None,
) -> dict[str, Any]:
    """Remove localagentbridge entries from Antigravity/Codex configs."""
    removed: list[str] = []
    if target in {"all", "antigravity"}:
        ag = antigravity_path or antigravity_config_path()
        if ag.exists():
            data = json.loads(ag.read_text(encoding="utf-8") or "{}")
            servers = data.get("mcpServers")
            if isinstance(servers, dict) and "localagentbridge" in servers:
                _backup_if_exists(ag)
                del servers["localagentbridge"]
                ag.write_text(
                    json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )
                removed.append("antigravity")
        sk = skill_path or antigravity_skill_path()
        if sk.exists():
            sk.unlink()
            removed.append("antigravity_skill")

    if target in {"all", "codex"}:
        cx = codex_path or codex_config_path()
        if cx.exists():
            text = cx.read_text(encoding="utf-8")
            if _CODEX_SECTION_RE.search(text):
                _backup_if_exists(cx)
                cleaned = _CODEX_SECTION_RE.sub("", text).strip()
                cx.write_text((cleaned + "\n") if cleaned else "", encoding="utf-8")
                removed.append("codex")

    return {"removed": removed}


def get_host_status(
    *,
    antigravity_path: Path | None = None,
    codex_path: Path | None = None,
    skill_path: Path | None = None,
) -> dict[str, Any]:
    """Inspect whether localagentbridge is registered in Antigravity and Codex."""
    ag = antigravity_path or antigravity_config_path()
    cx = codex_path or codex_config_path()
    sk = skill_path or antigravity_skill_path()

    ag_installed = False
    ag_cmd: str | None = None
    if ag.exists():
        try:
            data = json.loads(ag.read_text(encoding="utf-8") or "{}")
            entry = (data.get("mcpServers") or {}).get("localagentbridge")
            if isinstance(entry, dict):
                ag_installed = True
                ag_cmd = str(entry.get("command", "")) or None
        except (OSError, ValueError):
            pass

    cx_installed = False
    cx_cmd: str | None = None
    if cx.exists():
        try:
            tdata = tomllib.loads(cx.read_text(encoding="utf-8"))
            entry = (tdata.get("mcp_servers") or {}).get("localagentbridge")
            if isinstance(entry, dict):
                cx_installed = True
                cx_cmd = str(entry.get("command", "")) or None
        except (OSError, tomllib.TOMLDecodeError):
            pass

    return {
        "executable": default_lab_executable(),
        "antigravity": {
            "config_path": str(ag),
            "installed": ag_installed,
            "command": ag_cmd,
        },
        "codex": {
            "config_path": str(cx),
            "installed": cx_installed,
            "command": cx_cmd,
        },
        "antigravity_skill": {
            "skill_path": str(sk),
            "installed": sk.exists(),
        },
    }
