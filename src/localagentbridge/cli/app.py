"""Command-line entry point for LocalAgentBridge."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from localagentbridge import __version__
from localagentbridge.config.settings import default_config
from localagentbridge.infrastructure.monitoring.resources import collect_resource_snapshot


def build_parser() -> argparse.ArgumentParser:
    """Build the LAB CLI parser."""
    parser = argparse.ArgumentParser(
        prog="lab",
        description="Local-first bridge between coding agents and local AI tools.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("doctor", help="Inspect local environment, safe defaults, and resources.")

    models_parser = sub.add_parser("models", help="Inspect configured local models.")
    models_sub = models_parser.add_subparsers(dest="models_action")
    models_sub.add_parser("status", help="Show default provider and model configuration.")

    ws_parser = sub.add_parser("workspace", help="Manage registered workspaces.")
    ws_sub = ws_parser.add_subparsers(dest="workspace_action")
    ws_sub.add_parser("defaults", help="Show workspace safety defaults.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = default_config()

    if args.command == "doctor":
        resources = collect_resource_snapshot()
        report = {
            "version": __version__,
            "python": sys.version.split()[0],
            "provider": cfg.provider,
            "ollama_base_url": cfg.ollama_base_url,
            "workspace_read_only": cfg.workspace_read_only,
            "egress_mode": cfg.egress_mode,
            "git_enabled": cfg.git_enabled,
            "web_search_enabled": cfg.web_search_enabled,
            "ram_free_mb": resources.ram_free_mb,
            "vram_free_mb": resources.vram_free_mb,
        }
        print(json.dumps(report, indent=2))
        return 0

    if args.command == "models":
        print(json.dumps({"provider": cfg.provider, "ollama_base_url": cfg.ollama_base_url}))
        return 0

    if args.command == "workspace":
        print(json.dumps({"read_only": cfg.workspace_read_only, "egress_mode": cfg.egress_mode}))
        return 0

    return 0
