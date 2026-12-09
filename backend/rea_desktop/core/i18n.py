"""User-facing strings, shared by the terminal (cli.py), the window (web/) and errors raised in core/.

Files: web/i18n/<lang>.json. The language in effect is a context variable: the web layer sets it for each
request from settings, the CLI and the analysis process set it once at start, the MCP server keeps English
(AI clients read English best and answer the user in their own language).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Literal, cast

I18N_DIR = Path(__file__).resolve().parent.parent / "web" / "i18n"

Lang = Literal["en", "vi"]
LANGS: tuple[Lang, ...] = ("en", "vi")
DEFAULT_LANG: Lang = "en"

_current: ContextVar[Lang] = ContextVar("rea_desktop_lang", default=DEFAULT_LANG)


def as_lang(value: object) -> Lang:
    return cast(Lang, value) if value in LANGS else DEFAULT_LANG


def current_lang() -> Lang:
    return _current.get()


def set_lang(lang: object) -> None:
    """Language for the rest of this context (a request, a process)."""
    _current.set(as_lang(lang))


@contextmanager
def using_lang(lang: object) -> Iterator[None]:
    token = _current.set(as_lang(lang))
    try:
        yield
    finally:
        _current.reset(token)


@cache
def _load(lang: Lang) -> dict[str, str]:
    return json.loads((I18N_DIR / f"{lang}.json").read_text(encoding="utf-8"))


@cache
def _merged(lang: Lang) -> dict[str, str]:
    # a string missing from one language falls back to English instead of showing its key
    return {**_load(DEFAULT_LANG), **_load(lang)}


def strings(lang: str | None = None) -> dict[str, str]:
    return _merged(as_lang(lang) if lang else current_lang())


def t(key: str, lang: str | None = None, **kwargs: object) -> str:
    """Look up a string; unknown keys come back as the key itself so a missing string is visible."""
    text = strings(lang).get(key, key)
    return text.format(**kwargs) if kwargs else text


def stage_label(stage: str | None, lang: str | None = None) -> str:
    return t(f"stage_{stage or 'queued'}", lang)


def made_label(label: str, lang: str | None = None) -> str:
    text = strings(lang).get(f"made_{label}")
    return text if text is not None else label


def job_error_text(code: str | None, message: str | None, lang: str | None = None) -> str:
    """The error of a failed job in the language shown now. Common failures are translated from their
    code (the message saved on the job is in the language that was active when it failed)."""
    known = strings(lang).get(f"job_err_{code}") if code else None
    return known or message or code or "?"


TIME_FORMATS: dict[Lang, str] = {
    "vi": "%d/%m/%Y %H:%M",  # 20/11/2026 00:44
    "en": "%Y-%m-%d %H:%M",  # 2026-11-20 00:44: no day/month confusion
}


def local_time(iso_utc: str, lang: str | None = None) -> str:
    """'2026-11-19T17:44:16+00:00' -> local date and time in the computer's time zone."""
    fmt = TIME_FORMATS[as_lang(lang) if lang else current_lang()]
    return datetime.fromisoformat(iso_utc).astimezone().strftime(fmt)
