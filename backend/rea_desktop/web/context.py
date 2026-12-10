"""What the web layer needs from the outside, passed in so tests can swap any of it."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from rea_desktop.core import vlm
from rea_desktop.core.connect import (
    claude_code_config_path,
    claude_desktop_config_path,
    codex_config_path,
    find_claude_cli,
)
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.proc import open_in_file_manager
from rea_desktop.core.settings import Settings, load_settings, save_settings
from rea_desktop.core.setup import ModelSetup
from rea_desktop.core.update import Updater


@dataclass
class WebContext:
    paths: AppPaths
    open_folder: Callable[[Path], None] = open_in_file_manager
    vlm_configured: Callable[[], bool] | None = None  # None: read Settings + keychain
    # Native "Save as" for job files; None in a plain browser, where the page offers a download link instead.
    save_file: Callable[[Path], bool] | None = None
    claude_config: Callable[[], Path] = claude_desktop_config_path
    claude_cli: Callable[[], Path | None] = find_claude_cli
    claude_code_config: Callable[[], Path] = claude_code_config_path
    codex_config: Callable[[], Path] = codex_config_path
    setup: ModelSetup | None = None  # first-run model downloads; None = treat models as present (tests, MCP)
    updater: Updater | None = None  # in-app updates; None outside the window (tests, plain browser)
    quit_app: Callable[[], None] | None = None  # close the window (to install an update)
    extra: dict[str, object] = field(default_factory=dict)

    @contextmanager
    def store(self) -> Iterator[JobStore]:
        # One connection per request: sqlite3 connections must stay on the thread that made them.
        s = JobStore(self.paths)
        try:
            yield s
        finally:
            s.close()

    def models_ready(self) -> bool:
        return self.setup is None or self.setup.snapshot().ready

    def vlm_ready(self) -> bool:
        return self.vlm_configured() if self.vlm_configured is not None else vlm.ready(self.paths)

    def settings(self) -> Settings:
        return load_settings(self.paths.settings_file).settings

    def save_settings(self, settings: Settings) -> None:
        save_settings(self.paths.settings_file, settings)
