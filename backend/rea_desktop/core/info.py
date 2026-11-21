"""Versions and folders, shown in Settings > About and by `rea-desktop info`."""

from __future__ import annotations

import platform
from pathlib import Path

from rea_desktop import __version__
from rea_desktop.adapters.rea import core_info
from rea_desktop.core.paths import app_paths


def app_info() -> dict[str, object]:
    paths = app_paths()
    return {
        "app_version": __version__,
        "core": core_info(),
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.machine()}",
        "data_dir": str(paths.data),
        "cache_dir": str(paths.cache),
        "ffmpeg_dir": _ffmpeg_dir(),
    }


def _ffmpeg_dir() -> str | None:
    from rea_desktop.core.errors import FfmpegMissingError
    from rea_desktop.core.proc import ffmpeg_dir

    try:
        return str(ffmpeg_dir())
    except FfmpegMissingError:
        return None


NOTICES = Path(__file__).resolve().parent.parent / "licenses" / "THIRD_PARTY_NOTICES.md"


def notices_text() -> str:
    return NOTICES.read_text(encoding="utf-8") if NOTICES.is_file() else ""
