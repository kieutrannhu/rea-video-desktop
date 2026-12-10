"""settings.json: defaults for every field, unknown fields ignored, broken files set aside (docs/03-data.md §5)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from rea_desktop.core.fileio import write_text_atomic

log = logging.getLogger(__name__)

SETTINGS_SCHEMA_VERSION = 1


class VlmSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")
    enabled: bool = False
    base_url: str = ""
    model: str = ""
    media: Literal["both", "video", "frames"] = "both"


class UiSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")
    sidebar_collapsed: bool = False


class UpdateSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")
    check: bool = True  # ask GitHub for a new version at start and every 24 h
    auto: bool = False  # download in the background, install when the window closes
    prerelease: bool = False  # also offer test versions (vX.Y.Z-rc.N)


class Settings(BaseModel):
    """The API key is NOT here: it lives in the OS keychain (keyring)."""

    model_config = ConfigDict(extra="ignore")
    schema_version: int = SETTINGS_SCHEMA_VERSION
    max_concurrent_jobs: int = Field(default=1, ge=1, le=2)
    default_lang: Literal["en", "zh"] = "en"
    vlm: VlmSettings = Field(default_factory=VlmSettings)
    ui_language: Literal["en", "vi"] = "en"
    ui: UiSettings = Field(default_factory=UiSettings)
    updates: UpdateSettings = Field(default_factory=UpdateSettings)


class SettingsLoad(BaseModel):
    settings: Settings
    broken_backup: str | None = None  # set when the old file could not be read and was set aside


def _drop(raw: dict[str, Any], loc: tuple[int | str, ...]) -> bool:
    """Remove the value at loc (a pydantic error location) from raw. False if it was not there."""
    node: Any = raw
    for key in loc[:-1]:
        if not isinstance(node, dict) or key not in node:
            return False
        node = node[key]
    if isinstance(node, dict) and loc and loc[-1] in node:
        del node[loc[-1]]
        return True
    return False


def _salvage(raw: dict[str, Any]) -> Settings:
    """Validate, dropping only the fields that fail (a value written by a newer or older version, or a
    hand edit), so one bad field never throws away the VLM address and the rest."""
    for _ in range(50):
        try:
            return Settings.model_validate(raw)
        except ValidationError as exc:
            dropped = [e["loc"] for e in exc.errors() if _drop(raw, tuple(e["loc"]))]
            if not dropped:
                raise
            log.warning("settings.json: ignored invalid fields %s", dropped)
    return Settings()


def load_settings(path: Path) -> SettingsLoad:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return SettingsLoad(settings=Settings())
    except OSError as exc:  # Windows: being replaced by another process right now; use defaults this time
        log.warning("settings.json not readable now: %s", exc)
        return SettingsLoad(settings=Settings())
    try:
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("settings.json is not an object")
        return SettingsLoad(settings=_salvage(raw))
    except (ValueError, ValidationError) as exc:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        backup = path.with_name(f"{path.name}.broken-{stamp}")
        try:
            path.replace(backup)
        except OSError:  # another process set it aside first
            return SettingsLoad(settings=Settings())
        log.warning("settings.json unreadable (%s), moved to %s", exc, backup.name)
        return SettingsLoad(settings=Settings(), broken_backup=backup.name)


def save_settings(path: Path, settings: Settings) -> None:
    write_text_atomic(path, settings.model_dump_json(indent=2))
