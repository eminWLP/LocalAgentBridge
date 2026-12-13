"""Standalone entry point used by PyInstaller for LocalAgentBridge Desktop."""

from localagentbridge.bootstrap import main_desktop

if __name__ == "__main__":
    raise SystemExit(main_desktop())
