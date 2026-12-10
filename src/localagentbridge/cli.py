"""Command-line entry point for LocalAgentBridge."""

from __future__ import annotations

import argparse

from localagentbridge import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the initial CLI parser."""

    parser = argparse.ArgumentParser(
        prog="lab",
        description="Local-first bridge between coding agents and local AI tools.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main() -> int:
    """Run the CLI. Sprint 0 intentionally exposes no product commands."""

    build_parser().parse_args()
    return 0
