"""Read a finished rea-video output folder into a ResultView for the Result screen.

Shot facts come from the VIDEO.md shot files (video/shots/NN.md, a public layered format); prompts come from
the core's own `shot_prompts` so the app shows exactly what the core would put in a remake plan. Every field
is optional: a missing or odd file leaves that part empty instead of failing the whole screen.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import yaml

from rea_desktop.adapters.corelock import with_core_lock
from rea_desktop.core.models import ResultView, ShotView, SpeechLine

log = logging.getLogger(__name__)

AUDIO_KEYS = ("vocals", "music", "effects")


def _frontmatter(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    data = yaml.safe_load(text[3:end])
    return data if isinstance(data, dict) else {}


def _body(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end >= 0:
            return text[end + 4 :].lstrip("\n")
    return text


def _shot_prompt(record: dict[str, Any]) -> str | None:
    """Same choice as rea_video.generation: the shot's video prompt, else the reviewed / VLM description."""
    from rea_video.plan import shot_prompts

    try:
        p = shot_prompts(record) or {}
    except Exception:  # the core's helper must never break the screen
        log.debug("shot_prompts failed", exc_info=True)
        p = {}
    text = p.get("video_prompt_en") or p.get("video_prompt")
    if not text:
        text = (record.get("review") or record.get("vlm") or {}).get("description")
    return text.strip() if isinstance(text, str) and text.strip() else None


def _rel(out: Path, p: Path) -> str | None:
    return p.relative_to(out).as_posix() if p.is_file() else None


def read_shots(out: Path, records: list[dict[str, Any]]) -> list[ShotView]:
    shots: list[ShotView] = []
    for f in sorted((out / "video" / "shots").glob("*.md")):
        try:
            fm = _frontmatter(f)
        except (OSError, yaml.YAMLError):
            log.warning("unreadable shot file %s", f.name)
            continue
        n = int(fm.get("shot") or len(shots) + 1)
        time = fm.get("time") or [0.0, 0.0]
        inferred = fm.get("inferred") or {}
        frames = fm.get("frames") or {}
        record = records[n - 1] if 0 < n <= len(records) else {}
        first = out / "shots" / f"shot_{n:03d}_first.jpg"
        sheet = out / str(frames.get("sheet") or f"shots/shot_{n:03d}.jpg")
        shots.append(
            ShotView(
                index=n,
                start_s=float(time[0]),
                end_s=float(time[1]),
                made=inferred.get("made"),
                p=float(inferred["p"]) if inferred.get("p") is not None else None,
                low_confidence="low_confidence" in (fm.get("flags") or []),
                thumb=_rel(out, first) or _rel(out, sheet),
                sheet=_rel(out, sheet),
                verdict=record.get("verdict"),
                prompt=_shot_prompt(record) if record else None,
            )
        )
    return shots


@with_core_lock
def read_result(out: Path) -> ResultView:
    from rea_video.i18n import set_lang

    b: dict[str, Any] = {}
    if (out / "breakdown.json").is_file():
        b = json.loads((out / "breakdown.json").read_text(encoding="utf-8"))
    set_lang(b.get("lang") or "en")
    records = b.get("shots") or []

    audio = b.get("audio") or {}
    audio_files = {k: rel for k in AUDIO_KEYS if (rel := _rel(out, out / "stems" / f"{k}.wav"))}
    speech = [
        SpeechLine(start_s=float(x["start"]), end_s=float(x["end"]), text=str(x["text"]))
        for x in ((b.get("speech") or {}).get("lines") or [])
        if isinstance(x, dict) and x.get("text") and x.get("start") is not None and x.get("end") is not None
    ]
    remake = out / "video" / "remake.md"
    return ResultView(
        shots=read_shots(out, records),
        audio_files=audio_files,
        bpm=audio.get("tempo_bpm"),
        voice_present=(audio.get("voice") or {}).get("present"),
        music_present=(audio.get("music") or {}).get("present"),
        subtitles_file=_rel(out, out / "packaging" / "subtitles.srt"),
        speech=speech,
        remake_md=_body(remake) if remake.is_file() else None,
        has_report=(out / "report.html").is_file(),
    )
