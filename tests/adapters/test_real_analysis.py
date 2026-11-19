"""Contract tests against the real rea-video core (slow: ffmpeg + ~460 MB of models).

Run with `uv run pytest -m slow`. Models are read from the app's real cache folder so they are not
downloaded again for every run; job data goes to a temporary folder.
"""

from __future__ import annotations

import threading
import time

import psutil
import pytest

from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import JobStatus
from rea_desktop.core.paths import AppPaths, app_paths
from rea_desktop.core.worker import Worker
from tests.conftest import SAMPLE_VIDEOS

pytestmark = pytest.mark.slow


@pytest.fixture
def real_paths(tmp_paths: AppPaths) -> AppPaths:
    return AppPaths(
        data=tmp_paths.data, cache=app_paths().cache, config=tmp_paths.config, logs=tmp_paths.logs
    )


def _analyze(paths: AppPaths, name: str) -> tuple[JobStore, str, float]:
    store = JobStore(paths)
    job, _ = store.create(SAMPLE_VIDEOS / name)
    t0 = time.monotonic()
    final = Worker(paths, poll_s=0.5).run_once()
    assert final is not None
    return store, job.id, time.monotonic() - t0


def test_short_video_end_to_end(real_paths: AppPaths) -> None:
    store, job_id, seconds = _analyze(real_paths, "dual_role.mp4")
    job = store.get(job_id)
    out = store.job_dir(job_id)
    log = (out / "analysis.log").read_text(encoding="utf-8") if (out / "analysis.log").exists() else ""
    assert job.status is JobStatus.DONE, f"{job.error_code}: {job.error_message}\n{log[-2000:]}"
    assert job.shot_count and job.shot_count >= 5
    assert job.progress == 1 and job.made_summary
    for f in ("VIDEO.md", "report.html", "breakdown.json", "job.json"):
        assert (out / f).is_file(), f
    print(f"\n19 s video: {job.shot_count} shots in {seconds:.0f} s")


def test_many_shots_video_needs_the_frame_patch(real_paths: AppPaths) -> None:
    store, job_id, seconds = _analyze(real_paths, "unboxing.mp4")
    job = store.get(job_id)
    log = (store.job_dir(job_id) / "analysis.log").read_text(encoding="utf-8")
    assert job.status is JobStatus.DONE, f"{job.error_code}: {job.error_message}\n{log[-2000:]}"
    assert job.shot_count and job.shot_count > 50
    print(f"\n72 s video: {job.shot_count} shots in {seconds:.0f} s")


def test_cancel_real_analysis(real_paths: AppPaths) -> None:
    store = JobStore(real_paths)
    job, _ = store.create(SAMPLE_VIDEOS / "unboxing.mp4")
    t = threading.Thread(target=lambda: Worker(real_paths, poll_s=0.5).run_once())
    t.start()
    deadline = time.monotonic() + 180
    while store.get(job.id).stage not in ("classify", "speech", "report") and time.monotonic() < deadline:
        time.sleep(0.5)
    child_pid = store.get(job.id).worker_pid
    assert child_pid
    started = time.monotonic()
    store.request_cancel(job.id)
    t.join(30)
    took = time.monotonic() - started
    assert store.get(job.id).status is JobStatus.CANCELLED
    assert took < 10, took
    leftovers = [
        p.info["name"]
        for p in psutil.process_iter(["name", "ppid"])
        if p.info["ppid"] == child_pid and "ffmpeg" in (p.info["name"] or "")
    ]
    assert not leftovers and not psutil.pid_exists(child_pid)
    print(f"\ncancelled in {took:.1f} s")
