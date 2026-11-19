"""What the web layer needs from the outside, passed in so tests can swap any of it."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from rea_desktop.core.connect import claude_desktop_config_path
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.proc import open_in_file_manager
from rea_desktop.core.settings import Settings, load_settings, save_settings

VLM_ENV = ("REA_VLM_BASE_URL", "REA_VLM_API_KEY", "REA_VLM_MODEL")


def vlm_configured_from_env() -> bool:
    # Until the Settings screen exists (keyring), the VLM is available only through REA_VLM_* variables.
    return all(os.environ.get(k) for k in VLM_ENV)


@dataclass
class WebContext:
    paths: AppPaths
    open_folder: Callable[[Path], None] = open_in_file_manager
    vlm_configured: Callable[[], bool] = vlm_configured_from_env
    # Native "Save as" for job files; None in a plain browser, where the page offers a download link instead.
    save_file: Callable[[Path], bool] | None = None
    claude_config: Callable[[], Path] = claude_desktop_config_path
    extra: dict[str, object] = field(default_factory=dict)

    @contextmanager
    def store(self) -> Iterator[JobStore]:
        # One connection per request: sqlite3 connections must stay on the thread that made them.
        s = JobStore(self.paths)
        try:
            yield s
        finally:
            s.close()

    def settings(self) -> Settings:
        return load_settings(self.paths.settings_file).settings

    def save_settings(self, settings: Settings) -> None:
        save_settings(self.paths.settings_file, settings)
