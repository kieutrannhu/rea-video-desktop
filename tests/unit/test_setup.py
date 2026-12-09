from __future__ import annotations

import time
from pathlib import Path

import pytest

from rea_desktop.core.errors import FfmpegMissingError
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.setup import ModelSetup
from tests.fake_models import Gate, items


def _setup(paths: AppPaths, **kw: object) -> ModelSetup:
    return ModelSetup(paths, items_factory=items(**kw), ffmpeg_check=lambda: Path("/usr/bin"))  # type: ignore[arg-type]


def test_empty_folder_needs_setup_then_downloads_everything(
    tmp_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("REA_VIDEO_MODELS", raising=False)
    s = _setup(tmp_paths, fail_optional=False)
    assert s.needs_setup() and not s.snapshot().ready
    assert s.start() and not s.start()  # a second start while running is ignored
    s.wait(10)
    snap = s.snapshot()
    assert snap.ready and not snap.running and snap.percent == 100
    assert all(i.status == "done" for i in snap.items)
    assert not list(tmp_paths.models_dir.glob("*.part"))  # nothing half-written left behind
    assert not _setup(tmp_paths).needs_setup()  # next launch: quick file check, no screen


def test_optional_failure_only_warns(tmp_paths: AppPaths) -> None:
    s = _setup(tmp_paths)
    s.start()
    s.wait(10)
    snap = s.snapshot()
    speakers = next(i for i in snap.items if i.key == "speakers")
    assert speakers.status == "warning" and speakers.message == "e_download_checksum"
    assert snap.ready and not s.needs_setup()  # optional models never block the app


def test_required_failure_blocks_and_retry_recovers(
    tmp_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = _setup(tmp_paths, fail_required=True)
    s.start()
    s.wait(10)
    snap = s.snapshot()
    effects = next(i for i in snap.items if i.key == "effects")
    assert effects.status == "failed" and effects.message == "e_download_network"
    assert not snap.ready and snap.failed_required
    # other items still downloaded: one failure does not stop the rest
    assert next(i for i in snap.items if i.key == "speech").status == "done"
    # the network comes back
    s.items_factory = items(fail_required=False)
    s._items = list(s.items_factory())
    s.start()
    s.wait(10)
    assert s.snapshot().ready


def test_progress_follows_part_files(tmp_paths: AppPaths) -> None:
    gate = Gate()
    s = _setup(tmp_paths, gate=gate)
    s.start()
    stems = s.snapshot().items[1]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        stems = next(i for i in s.snapshot().items if i.key == "stems")
        if stems.status == "running" and stems.done_bytes:
            break
        time.sleep(0.1)
    assert stems.status == "running" and 0 < stems.percent < 100
    assert 0 < s.snapshot().percent < 100
    gate.release.set()
    s.wait(10)
    assert s.snapshot().ready


def test_missing_ffmpeg_blocks(tmp_paths: AppPaths) -> None:
    def no_ffmpeg() -> Path:
        raise FfmpegMissingError("Không tìm thấy ffmpeg.")

    s = ModelSetup(tmp_paths, items_factory=items(fail_optional=False), ffmpeg_check=no_ffmpeg)
    s.start()
    s.wait(10)
    ff = next(i for i in s.snapshot().items if i.key == "ffmpeg")
    assert ff.status == "failed" and not s.snapshot().ready
