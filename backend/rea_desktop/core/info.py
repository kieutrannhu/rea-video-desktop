"""Versions and folders, shown in Settings > About and by `rea-desktop info`."""

from __future__ import annotations

import platform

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
    }
