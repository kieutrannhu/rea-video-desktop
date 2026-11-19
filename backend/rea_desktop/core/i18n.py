"""User-facing strings, shared by the terminal (cli.py) and the window (web/). Files: web/i18n/<lang>.json."""

from __future__ import annotations

import json
from datetime import datetime
from functools import cache
from pathlib import Path

I18N_DIR = Path(__file__).resolve().parent.parent / "web" / "i18n"


@cache
def strings(lang: str = "vi") -> dict[str, str]:
    return json.loads((I18N_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def t(key: str, lang: str = "vi", **kwargs: object) -> str:
    """Look up a string; unknown keys come back as the key itself so a missing string is visible."""
    text = strings(lang).get(key, key)
    return text.format(**kwargs) if kwargs else text


def stage_label(stage: str | None, lang: str = "vi") -> str:
    return t(f"stage_{stage or 'queued'}", lang)


def made_label(label: str, lang: str = "vi") -> str:
    key = f"made_{label}"
    text = strings(lang).get(key)
    return text if text is not None else label


def local_time(iso_utc: str) -> str:
    """'2026-11-19T17:44:16+00:00' -> '20/11/2026 00:44' in the computer's time zone."""
    return datetime.fromisoformat(iso_utc).astimezone().strftime("%d/%m/%Y %H:%M")
