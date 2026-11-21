"""ffmpeg location and child-process helpers (rules: cross-platform.md)."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from rea_desktop.core.errors import FfmpegMissingError

IS_WINDOWS = sys.platform == "win32"
_EXE = ".exe" if IS_WINDOWS else ""


def bundled_ffmpeg_dir() -> Path | None:
    """ffmpeg shipped next to the frozen app (PyInstaller sets sys._MEIPASS)."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        return None
    d = Path(base) / "ffmpeg"
    return d if (d / f"ffmpeg{_EXE}").is_file() else None


def ffmpeg_dir() -> Path:
    """Folder holding ffmpeg and ffprobe: bundled, then REA_DESKTOP_FFMPEG, then PATH."""
    if (d := bundled_ffmpeg_dir()) is not None:
        return d
    if env := os.environ.get("REA_DESKTOP_FFMPEG"):
        p = Path(env)
        d = p if p.is_dir() else p.parent
        if (d / f"ffmpeg{_EXE}").is_file() and (d / f"ffprobe{_EXE}").is_file():
            return d
        raise FfmpegMissingError(f"REA_DESKTOP_FFMPEG trỏ tới {env} nhưng không thấy ffmpeg và ffprobe ở đó.")
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if ff and fp:
        return Path(ff).parent
    raise FfmpegMissingError("Không tìm thấy ffmpeg. Cài ffmpeg (Mac: brew install ffmpeg) rồi mở lại app.")


def put_ffmpeg_first_on_path(env: dict[str, str] | None = None) -> dict[str, str]:
    """The core calls `ffmpeg` / `ffprobe` by name, so the chosen folder must come first on PATH."""
    target = os.environ if env is None else env
    d = str(ffmpeg_dir())
    parts = [p for p in target.get("PATH", "").split(os.pathsep) if p and p != d]
    target["PATH"] = os.pathsep.join([d, *parts])
    return dict(target)


def no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WINDOWS else 0


def patch_popen_no_window(popen_cls: type, flag: int) -> bool:
    """Make `flag` the default creationflags of popen_cls. Returns False if it was already patched.

    Only calls that pass no flags (or 0) change; a caller asking for specific flags keeps them.
    """
    original = popen_cls.__init__
    if getattr(original, "_rea_no_window", False):
        return False

    def __init__(self: Any, *args: Any, **kwargs: Any) -> None:
        # creationflags is the 13th positional parameter of Popen: nobody passes it that way
        if len(args) < 13 and not kwargs.get("creationflags"):
            kwargs["creationflags"] = flag
        original(self, *args, **kwargs)

    __init__._rea_no_window = True  # type: ignore[attr-defined]
    __init__.__wrapped__ = original  # type: ignore[attr-defined]
    popen_cls.__init__ = __init__  # type: ignore[method-assign]
    return True


def hide_child_windows() -> None:
    """Windows: every child process of this process starts without a console window.

    The core runs ffmpeg / ffprobe through subprocess about two dozen times per analysis and never sets
    CREATE_NO_WINDOW, so in the windowed app each call would flash a black console window. Patching
    Popen covers subprocess.run / check_output / call too (they all build a Popen). See vendor/PATCHES.md.
    """
    if IS_WINDOWS:
        patch_popen_no_window(subprocess.Popen, no_window_flags())


def ensure_std_streams() -> None:
    """A windowed Windows app has no stdout / stderr (sys.stdout is None): give code that writes to them
    a sink instead of a crash. Existing streams write UTF-8. Must run before anything prints."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is None:
            setattr(sys, name, Path(os.devnull).open("w", encoding="utf-8"))  # noqa: SIM115 - lives for the process
        elif isinstance(stream, io.TextIOWrapper) and stream.encoding.lower().replace("-", "") != "utf8":
            # Windows pipes use the ANSI code page (cp1252), which cannot write Vietnamese file names
            stream.reconfigure(encoding="utf-8", errors="replace")


def open_in_file_manager(path: Path) -> None:
    """Show a folder in Finder / Explorer."""
    if IS_WINDOWS:
        os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606 - Windows only
    else:
        subprocess.run(["open", str(path)], check=False, timeout=10)
