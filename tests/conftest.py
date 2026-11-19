from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from rea_desktop.core.jobs import JobStore
from rea_desktop.core.paths import AppPaths

REPO = Path(__file__).resolve().parents[1]
SAMPLE_VIDEOS = REPO / "vendor" / "rea-video" / "docs" / "cases" / "videos"


@pytest.fixture
def tmp_paths(tmp_path: Path) -> AppPaths:
    # A Vietnamese name with spaces on purpose (rules: cross-platform.md / testing.md).
    root = tmp_path / "Dữ liệu thử nghiệm"
    return AppPaths(data=root / "data", cache=root / "cache", config=root / "config", logs=root / "logs")


@pytest.fixture
def store(tmp_paths: AppPaths) -> Iterator[JobStore]:
    s = JobStore(tmp_paths)
    yield s
    s.close()


@pytest.fixture
def video(tmp_path: Path) -> Path:
    """A fake 'video' file: enough for job bookkeeping tests that never run the core."""
    p = tmp_path / "Video quảng cáo nước ép.mp4"
    p.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 1000)
    return p
