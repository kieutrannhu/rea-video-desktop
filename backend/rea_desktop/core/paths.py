"""Per-OS folders for data, cache, config and logs (docs/03-data.md, section 2)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import PlatformDirs

from rea_desktop import APP_NAME


@dataclass(frozen=True, slots=True)
class AppPaths:
    data: Path
    cache: Path
    config: Path
    logs: Path

    @property
    def jobs_db(self) -> Path:
        return self.data / "jobs.db"

    @property
    def jobs_dir(self) -> Path:
        return self.data / "jobs"

    @property
    def models_dir(self) -> Path:
        return self.cache / "models"

    @property
    def settings_file(self) -> Path:
        return self.config / "settings.json"


def app_paths() -> AppPaths:
    """REA_DESKTOP_DATA_DIR moves only the data folder (jobs.db + results), for trying things out without
    touching the real history. Models stay in the shared cache so they are not downloaded again."""
    dirs = PlatformDirs(appname=APP_NAME, appauthor=False)
    override = os.environ.get("REA_DESKTOP_DATA_DIR")
    return AppPaths(
        data=Path(override).expanduser().resolve() if override else Path(dirs.user_data_dir),
        cache=Path(dirs.user_cache_dir),
        config=Path(dirs.user_config_dir),
        logs=Path(dirs.user_log_dir),
    )
