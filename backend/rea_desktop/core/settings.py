"""settings.json: defaults for every field, unknown fields ignored, broken files set aside (docs/03-data.md §5)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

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


class Settings(BaseModel):
    """The API key is NOT here: it lives in the OS keychain (keyring)."""

    model_config = ConfigDict(extra="ignore")
    schema_version: int = SETTINGS_SCHEMA_VERSION
    max_concurrent_jobs: int = Field(default=1, ge=1, le=2)
    default_lang: Literal["en", "zh"] = "en"
    vlm: VlmSettings = Field(default_factory=VlmSettings)
    ui_language: Literal["vi"] = "vi"
    ui: UiSettings = Field(default_factory=UiSettings)


class SettingsLoad(BaseModel):
    settings: Settings
    broken_backup: str | None = None  # set when the old file could not be read and was set aside


def load_settings(path: Path) -> SettingsLoad:
    if not path.is_file():
        return SettingsLoad(settings=Settings())
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("settings.json is not an object")
        return SettingsLoad(settings=Settings.model_validate(raw))
    except (ValueError, ValidationError) as exc:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        backup = path.with_name(f"{path.name}.broken-{stamp}")
        path.replace(backup)
        log.warning("settings.json unreadable (%s), moved to %s", exc, backup.name)
        return SettingsLoad(settings=Settings(), broken_backup=backup.name)


def save_settings(path: Path, settings: Settings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(path)
