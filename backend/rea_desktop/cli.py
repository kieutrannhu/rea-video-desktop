"""Command-line entry point: `rea-desktop [app|mcp|analyze|info]`."""

from __future__ import annotations

import argparse
import contextlib
import json
import multiprocessing
import signal
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, TextIO, cast

from rea_desktop import __version__

if TYPE_CHECKING:  # heavy modules are imported lazily so `--version` and `mcp` start fast
    from rea_desktop.core.models import Job
    from rea_desktop.core.runner import ForegroundJob

EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_CANCELLED = 0, 1, 2, 130


def _cmd_app(_: argparse.Namespace) -> int:
    from rea_desktop.desktop import run_desktop

    return run_desktop()


def _cmd_mcp(_: argparse.Namespace) -> int:
    from rea_desktop.mcp.server import run_stdio

    run_stdio()
    return 0


def _cmd_info(_: argparse.Namespace) -> int:
    from rea_desktop.core.info import app_info

    print(json.dumps(app_info(), ensure_ascii=False, indent=2))
    return 0


# ---- analyze ---------------------------------------------------------------------------------------


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    s = round(seconds)
    return f"{s // 60}:{s % 60:02d}"


def _bar(progress: float, width: int = 20) -> str:
    filled = round(progress * width)
    return "█" * filled + "░" * (width - filled)


class ProgressPrinter:
    """One updating line on a terminal; one line per stage change when output is redirected."""

    def __init__(self, out: TextIO, started: float) -> None:
        self.out = out
        self.started = started
        self.tty = out.isatty()
        self.last_stage: str | None = None

    def __call__(self, job: Job) -> None:
        from rea_desktop.core.i18n import stage_label

        if job.status.finished:
            if self.tty:
                self.out.write("\r\033[K")
            return
        label = stage_label(job.stage if job.status.value == "running" else "queued")
        elapsed = fmt_duration(time.monotonic() - self.started)
        if self.tty:
            self.out.write(f"\r\033[K[{_bar(job.progress)}] {job.progress:4.0%}  {label} · {elapsed}")
            self.out.flush()
        elif job.stage != self.last_stage:
            self.out.write(f"{job.progress:4.0%}  {label} · {elapsed}\n")
        self.last_stage = job.stage


def _summary_lines(job: Job, out_dir: Path) -> list[str]:
    from rea_desktop.core.i18n import made_label, t

    mix = sorted((job.made_summary or {}).items(), key=lambda kv: -kv[1])
    parts = [f"{made_label(k)} {v:.0%}" for k, v in mix if v >= 0.005]
    lines = [" · ".join([t("cli_done", took=_took(job), shots=job.shot_count or 0), *parts])]
    lines.append(f"  {t('cli_report')}: {out_dir / 'report.html'}")
    lines.append(f"  {t('cli_for_ai')}: {out_dir / 'VIDEO.md'}")
    if job.vlm_used:
        lines.append(f"  {t('cli_prompts_vlm')}")
    else:
        lines.append(f"  {t('cli_prompts_missing')}")
        if job.options.use_vlm:
            lines.append(f"  ⚠ {t('cli_vlm_failed')}")
    return lines


def _took(job: Job) -> str:
    from datetime import datetime

    if not (job.started_at and job.finished_at):
        return "?"
    delta = datetime.fromisoformat(job.finished_at) - datetime.fromisoformat(job.started_at)
    return fmt_duration(delta.total_seconds())


def run_analyze(
    args: argparse.Namespace,
    make_runner: Callable[[], ForegroundJob] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    # read sys.stdout / sys.stderr now, not at import: main() replaces missing ones (windowed Windows app)
    out = out if out is not None else cast(TextIO, sys.stdout)
    err = err if err is not None else cast(TextIO, sys.stderr)
    from rea_desktop.core import vlm
    from rea_desktop.core.errors import ReaDesktopError
    from rea_desktop.core.i18n import job_error_text, local_time, t
    from rea_desktop.core.models import JobOptions, JobStatus
    from rea_desktop.core.paths import app_paths
    from rea_desktop.core.runner import ForegroundJob

    if args.vlm and not vlm.ready(app_paths()):
        print(t("cli_vlm_missing"), file=err)
        return EXIT_USAGE
    runner = make_runner() if make_runner else ForegroundJob(app_paths())
    try:
        try:
            job, created = runner.submit(
                Path(args.video), JobOptions(lang=args.lang, use_vlm=args.vlm), args.force
            )
        except ReaDesktopError as exc:
            print(f"✗ {exc.message}", file=err)
            return EXIT_USAGE
        out_dir = runner.store.job_dir(job.id)
        if not created:
            print(t("cli_already_done", when=local_time(job.created_at)), file=err)
            final = job
        else:
            if not args.json:
                print(t("cli_analyzing", name=job.video_name), file=err)
            printer = ProgressPrinter(err, time.monotonic()) if not args.json else (lambda _j: None)
            try:
                final = runner.wait(job.id, printer)
            except KeyboardInterrupt:
                # `uv run` forwards the same Ctrl+C once more, and impatient users press it again:
                # ignore further Ctrl+C until the cancel has finished cleanly (it takes a few seconds).
                previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
                print(f"\n{t('cli_cancelling')}", file=err)
                try:
                    with contextlib.suppress(ReaDesktopError):  # it finished in the same instant
                        runner.cancel(job.id)
                    final = runner.wait(job.id)
                finally:
                    signal.signal(signal.SIGINT, previous)
        if args.json:
            print(final.model_dump_json(indent=2), file=out)
        elif final.status is JobStatus.DONE:
            print("\n".join(_summary_lines(final, out_dir)), file=out)
        elif final.status is JobStatus.CANCELLED:
            print(t("cli_cancelled"), file=err)
        else:
            print(t("cli_failed", message=job_error_text(final.error_code, final.error_message)), file=err)
            print(f"  {t('cli_log')}: {out_dir / 'analysis.log'}", file=err)
        return {
            JobStatus.DONE: EXIT_OK,
            JobStatus.CANCELLED: EXIT_CANCELLED,
        }.get(final.status, EXIT_FAILED)
    finally:
        runner.close()


def _cmd_analyze(args: argparse.Namespace) -> int:
    return run_analyze(args)


# ---- parser ----------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rea-desktop", description="Reverse-engineer how a video was made.")
    parser.add_argument("--version", action="version", version=f"rea-desktop {__version__}")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("app", help="open the desktop window (default)").set_defaults(func=_cmd_app)
    sub.add_parser("mcp", help="run the MCP server over stdio").set_defaults(func=_cmd_mcp)
    an = sub.add_parser("analyze", help="analyze a video in the terminal")
    an.add_argument("video", help="path to a video file on this computer")
    an.add_argument("--force", action="store_true", help="analyze again even if this video was done before")
    an.add_argument("--vlm", action="store_true", help="use the VLM from REA_VLM_* (sends frames out, paid)")
    an.add_argument("--lang", choices=["en", "zh"], default="en", help="report language (default: en)")
    an.add_argument("--json", action="store_true", help="print the finished job as JSON on stdout")
    an.set_defaults(func=_cmd_analyze)
    sub.add_parser("info", help="print versions and data folders").set_defaults(func=_cmd_info)
    return parser


def _ffmpeg_on_path() -> None:
    """The core calls `ffmpeg` by name, also outside analyses (e.g. rewriting reports after a review sent
    over MCP). Apps such as Claude Desktop start us with a minimal PATH, so put our ffmpeg first."""
    from rea_desktop.core.errors import FfmpegMissingError
    from rea_desktop.core.proc import put_ffmpeg_first_on_path

    with contextlib.suppress(FfmpegMissingError):  # the setup screen reports a missing ffmpeg
        put_ffmpeg_first_on_path()


def _clean_argv(argv: list[str]) -> list[str]:
    """macOS may pass '-psn_0_12345' when the app is opened from Finder: not ours, drop it."""
    return [a for a in argv if not a.startswith("-psn_")]


def setup_logging(cmd: str | None) -> None:
    """Log to a rotating file in the OS log folder, so problems on a user's machine leave a trace.
    Never to stdout: in `mcp` mode stdout belongs to the MCP protocol."""
    import logging
    from logging.handlers import RotatingFileHandler

    from rea_desktop.core.paths import app_paths

    try:
        logs = app_paths().logs
        logs.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = RotatingFileHandler(
            logs / f"rea-desktop-{cmd or 'app'}.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8"
        )
    except OSError:
        return  # a read-only home must not stop the app
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def _use_settings_language() -> None:
    from rea_desktop.core.i18n import set_lang
    from rea_desktop.core.paths import app_paths
    from rea_desktop.core.settings import load_settings

    set_lang(load_settings(app_paths().settings_file).settings.ui_language)


def main(argv: list[str] | None = None) -> int:
    from rea_desktop.core.net import disable_library_telemetry

    disable_library_telemetry()  # first: nothing may leave the computer unless the user turns on a VLM
    from rea_desktop.core.proc import ensure_std_streams, hide_child_windows

    ensure_std_streams()  # windowed Windows app: stdout / stderr are None
    hide_child_windows()  # Windows: no console window flashing for each ffmpeg call (also in children)
    multiprocessing.freeze_support()  # a frozen app's analysis children start through here
    from rea_desktop.core.net import prefer_ipv4_first

    prefer_ipv4_first()  # see core/net.py: broken IPv6 made every request stall for minutes
    _ffmpeg_on_path()
    args = build_parser().parse_args(_clean_argv(sys.argv[1:] if argv is None else argv))
    if args.cmd != "mcp":  # the MCP server answers AI clients in English
        _use_settings_language()
    if args.cmd in (None, "app", "mcp"):
        setup_logging(args.cmd)
    func = getattr(args, "func", _cmd_app)
    return int(func(args))
