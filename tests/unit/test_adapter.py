from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from rea_desktop.adapters import patches
from rea_desktop.adapters.patches import (
    MAX_FRAMES_PER_CALL,
    PatchMismatchError,
    _check_signature,
    chunked_extract_frames,
)
from rea_desktop.adapters.rea import ProgressFromLog, read_summary


def test_chunked_extract_frames_splits_and_keeps_every_pick() -> None:
    calls: list[list[tuple[int, str]]] = []

    def original(path: str, picks: list[tuple[int, str]], width: int | None = None) -> list[Path]:
        calls.append(picks)
        return [Path(p) for _, p in picks]

    picks = [(n, f"f{n}.jpg") for n in range(138)] + [(5, "dup5.jpg"), (-3, "neg.jpg")]
    out = chunked_extract_frames(original)("v.mp4", picks, 320)
    assert all(len({max(0, n) for n, _ in c}) <= MAX_FRAMES_PER_CALL for c in calls)
    assert len(calls) == 3
    assert sorted(map(str, out)) == sorted(p for _, p in picks)


def test_small_requests_are_passed_through_once() -> None:
    calls = []

    def original(path: str, picks: list[tuple[int, str]], width: int | None = None) -> list[Path]:
        calls.append(picks)
        return []

    chunked_extract_frames(original)("v.mp4", [(1, "a"), (2, "b")])
    assert calls == [[(1, "a"), (2, "b")]]


def test_patch_refuses_changed_core_signature() -> None:
    def changed(path: str, picks: list[object], width: int | None = None, fps: float = 1) -> list[Path]:
        return []

    with pytest.raises(PatchMismatchError):
        _check_signature(changed, ["path", "picks", "width"])


def test_apply_patches_targets_real_core() -> None:
    from rea_video import media, pipeline, speakers

    patches._applied = False
    original, original_speakers = media.extract_frames, speakers.ensure_models
    try:
        patches.apply_patches()
        assert media.extract_frames is pipeline.extract_frames
        assert getattr(media.extract_frames, "__wrapped__", None) is original
    finally:
        media.extract_frames = original
        pipeline.extract_frames = original
        speakers.ensure_models = original_speakers  # leave the core as other tests expect it
        patches._applied = False


def test_progress_from_core_log_lines() -> None:
    seen: list[tuple[float, str]] = []
    h = ProgressFromLog(lambda p, s: seen.append((round(p, 3), s)))
    lg = logging.getLogger("test-progress")
    lg.addHandler(h)
    lg.setLevel(logging.INFO)
    try:
        lg.info("detected %d shots", 4)
        lg.info("separating stems (vocals / music) in the background")
        lg.info("%s 00:00-00:01 det=ai_video(70%%) dynamic", "shot_002")
        lg.info("rendered shots: scenes, full-size frames and the drawn layer (frames/)")
    finally:
        lg.removeHandler(h)
    stages = [s for _, s in seen]
    assert stages == ["shots", "stems", "classify", "report"]
    assert seen[2][0] == pytest.approx(0.25 + 0.55 * 0.5)
    assert [p for p, _ in seen] == sorted(p for p, _ in seen)


def test_read_summary_tolerates_missing_fields(tmp_path: Path) -> None:
    (tmp_path / "breakdown.json").write_text(json.dumps({"shots": [{}, {}]}), encoding="utf-8")
    s = read_summary(tmp_path)
    assert s == {"shot_count": 2, "duration_s": None, "made_summary": {}, "vlm_used": False}


def test_read_summary_fields(tmp_path: Path) -> None:
    b = {
        "summary": {
            "shots": 10,
            "duration": 19.0,
            "production_mix": [
                {"label": "code_render", "ratio": 0.5864},
                {"label": "ai_video", "ratio": 0.4136},
            ],
        },
        "analysis": {"vlm": {"used": False}},
    }
    (tmp_path / "breakdown.json").write_text(json.dumps(b), encoding="utf-8")
    s = read_summary(tmp_path)
    assert s["shot_count"] == 10 and s["made_summary"] == {"code_render": 0.5864, "ai_video": 0.4136}


def test_speaker_model_is_not_downloaded_again_after_a_checksum_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression (20/11/2026): every analysis re-downloaded the ~28 MB speaker model, then rejected it."""
    import os
    import time

    from rea_desktop.adapters.patches import SPEAKER_MARKER, guarded_speaker_models

    monkeypatch.setenv("REA_VIDEO_MODELS", str(tmp_path))
    calls: list[int] = []

    def broken() -> object:
        calls.append(1)
        raise OSError("checksum mismatch for 3dspeaker.onnx (28281165 bytes); delete it and retry")

    guarded = guarded_speaker_models(broken)
    with pytest.raises(OSError, match="checksum mismatch"):
        guarded()
    assert len(calls) == 1 and (tmp_path / SPEAKER_MARKER).is_file()
    for _ in range(3):  # later analyses: no download at all
        with pytest.raises(OSError, match="skipped"):
            guarded()
    assert len(calls) == 1
    with pytest.raises(OSError, match="checksum mismatch"):
        guarded(force=True)  # the setup screen's Retry always tries
    assert len(calls) == 2
    week_ago = time.time() - 8 * 24 * 3600
    os.utime(tmp_path / SPEAKER_MARKER, (week_ago, week_ago))
    with pytest.raises(OSError, match="checksum mismatch"):
        guarded()  # a week later: try once more, the source may be fixed
    assert len(calls) == 3

    def fixed() -> str:
        calls.append(1)
        return "ok"

    assert guarded_speaker_models(fixed)(force=True) == "ok"
    assert not (tmp_path / SPEAKER_MARKER).exists()  # works again: forget the failure


def test_other_errors_do_not_mark_the_model_bad(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from rea_desktop.adapters.patches import SPEAKER_MARKER, guarded_speaker_models

    monkeypatch.setenv("REA_VIDEO_MODELS", str(tmp_path))

    def offline() -> object:
        raise OSError("<urlopen error timed out>")

    with pytest.raises(OSError, match="timed out"):
        guarded_speaker_models(offline)()
    assert not (tmp_path / SPEAKER_MARKER).exists()  # a network blip must not disable speakers for a week


def test_apply_patches_guards_the_real_speaker_download() -> None:
    from rea_video import media, pipeline, speakers

    patches._applied = False
    originals = (media.extract_frames, speakers.ensure_models)
    try:
        patches.apply_patches()
        assert getattr(speakers.ensure_models, "__wrapped__", None) is originals[1]
    finally:
        media.extract_frames = pipeline.extract_frames = originals[0]
        speakers.ensure_models = originals[1]
        patches._applied = False
