"""Command-line entry point: `rea-desktop [app|mcp|analyze|info]`."""

from __future__ import annotations

import argparse
import json
import multiprocessing
import sys

from rea_desktop import __version__


def _cmd_app(_: argparse.Namespace) -> int:
    from rea_desktop.desktop import run_desktop

    return run_desktop()


def _cmd_mcp(_: argparse.Namespace) -> int:
    from rea_desktop.mcp.server import run_stdio

    run_stdio()
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    # Implemented in Step 6 (docs/PROJECT_STATUS.md). Kept here so the CLI shape is fixed early.
    print(f"analyze is not implemented yet: {args.video}", file=sys.stderr)
    return 2


def _cmd_info(_: argparse.Namespace) -> int:
    from rea_desktop.core.info import app_info

    print(json.dumps(app_info(), ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rea-desktop", description="Reverse-engineer how a video was made.")
    parser.add_argument("--version", action="version", version=f"rea-desktop {__version__}")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("app", help="open the desktop window (default)").set_defaults(func=_cmd_app)
    sub.add_parser("mcp", help="run the MCP server over stdio").set_defaults(func=_cmd_mcp)
    an = sub.add_parser("analyze", help="analyze a video without the window")
    an.add_argument("video")
    an.set_defaults(func=_cmd_analyze)
    sub.add_parser("info", help="print versions and data folders").set_defaults(func=_cmd_info)
    return parser


def main(argv: list[str] | None = None) -> int:
    multiprocessing.freeze_support()  # required for PyInstaller builds on Windows
    args = build_parser().parse_args(argv)
    func = getattr(args, "func", _cmd_app)
    return int(func(args))
