"""ffmpeg location and child-process helpers (rules: cross-platform.md)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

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


def open_in_file_manager(path: Path) -> None:
    """Show a folder in Finder / Explorer."""
    if IS_WINDOWS:
        os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606 - Windows only
    else:
        subprocess.run(["open", str(path)], check=False, timeout=10)
