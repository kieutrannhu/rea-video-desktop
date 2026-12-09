"""Runtime patches for known rea-video bugs (rules: upstream-rea-video.md, list: vendor/PATCHES.md).

Each patch checks the original function's signature first and fails loudly if the core changed, so a core
update can never silently run a stale patch.
"""

from __future__ import annotations

import inspect
import logging
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

# Patch 2 in vendor/PATCHES.md. ffmpeg 8.1.1 handled 100 frames per select= expression and failed at 138.
MAX_FRAMES_PER_CALL = 50

# Patch 3 in vendor/PATCHES.md: the speaker-embedding model's published file no longer matches the core's SHA-256.
SPEAKER_MARKER = ".speaker-model-checksum-failed"
SPEAKER_RETRY_AFTER_S = 7 * 24 * 3600

_applied = False


class PatchMismatchError(RuntimeError):
    """The core changed under a patch; review vendor/PATCHES.md before running."""


def _check_signature(fn: Callable[..., Any], expected: list[str]) -> None:
    got = list(inspect.signature(fn).parameters)
    if got != expected:
        raise PatchMismatchError(f"{fn.__module__}.{fn.__name__} parameters changed: {got} != {expected}")


def chunked_extract_frames(original: Callable[..., list[Path]]) -> Callable[..., list[Path]]:
    """Wrap media.extract_frames so one ffmpeg call never selects more than MAX_FRAMES_PER_CALL frames.

    The original groups picks by frame index and writes every requested path; calling it per batch of
    distinct frame indexes gives the same files and the same returned list order per batch.
    """

    def extract_frames(
        path: str | Path, picks: Sequence[tuple[int, str | Path]], width: int | None = None
    ) -> list[Path]:
        frames = sorted({max(0, int(n)) for n, _ in picks})
        if len(frames) <= MAX_FRAMES_PER_CALL:
            return original(path, list(picks), width)
        written: list[Path] = []
        for i in range(0, len(frames), MAX_FRAMES_PER_CALL):
            batch = set(frames[i : i + MAX_FRAMES_PER_CALL])
            written += original(path, [p for p in picks if max(0, int(p[0])) in batch], width)
        return written

    extract_frames.__wrapped__ = original  # type: ignore[attr-defined]
    return extract_frames


def guarded_speaker_models(original: Callable[[], Any]) -> Callable[..., Any]:
    """Wrap speakers.ensure_models: after a checksum mismatch, skip the ~28 MB re-download on every analysis.

    The core catches the error and reports the analysis without speakers, exactly as before; it just stops
    downloading a file it will reject. A marker in the models folder remembers the failure; after a week the
    download is tried again (the source may be fixed). force=True (the setup screen's Retry) always tries.
    """

    def ensure_models(force: bool = False) -> Any:
        from rea_video import speakers
        from rea_video.stems import models_dir

        root = models_dir()
        marker = root / SPEAKER_MARKER
        have = (root / speakers.EMB_NAME).is_file()
        if (
            not force
            and not have
            and marker.is_file()
            and time.time() - marker.stat().st_mtime < SPEAKER_RETRY_AFTER_S
        ):
            raise OSError("speaker model skipped: its download failed the checksum earlier (retried weekly)")
        try:
            got = original()
        except OSError as exc:
            if "checksum mismatch" in str(exc):
                root.mkdir(parents=True, exist_ok=True)
                marker.write_text(str(exc)[:300], encoding="utf-8")
            raise
        marker.unlink(missing_ok=True)
        return got

    ensure_models.__wrapped__ = original  # type: ignore[attr-defined]
    return ensure_models


def speaker_models_for_setup() -> Any:
    """The setup screen's download: a real attempt every time, recording the result for later analyses."""
    from rea_video import speakers

    original = getattr(speakers.ensure_models, "__wrapped__", speakers.ensure_models)
    return guarded_speaker_models(original)(force=True)


def apply_patches() -> None:
    """Apply all patches once, in the worker process, before calling the core."""
    global _applied
    if _applied:
        return
    from rea_video import media, pipeline

    original = media.extract_frames
    if getattr(original, "__wrapped__", None) is None:
        _check_signature(original, ["path", "picks", "width"])
        patched = chunked_extract_frames(original)
        media.extract_frames = patched
        pipeline.extract_frames = patched  # pipeline imported the name directly
        log.info("patched rea_video extract_frames (max %d frames per ffmpeg call)", MAX_FRAMES_PER_CALL)
    from rea_video import speakers

    if getattr(speakers.ensure_models, "__wrapped__", None) is None:
        _check_signature(speakers.ensure_models, [])
        speakers.ensure_models = guarded_speaker_models(speakers.ensure_models)
    _applied = True
