"""Worker supervision with fake children (no core, no ffmpeg). Child targets must be module-level (spawn)."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary, JobStatus
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.worker import Worker


def child_ok(job_id: str, paths: AppPaths) -> None:
    s = JobStore(paths)
    s.heartbeat(job_id, 0.5, "classify")
    s.finish_done(job_id, AnalysisSummary(shot_count=1, made_summary={"ai_video": 1.0}, vlm_used=False))
    s.close()


def child_dies(job_id: str, paths: AppPaths) -> None:
    raise SystemExit(3)


def child_hangs_with_grandchild(job_id: str, paths: AppPaths) -> None:
    # Stands in for the core running ffmpeg: a grandchild process that must be killed too.
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    (paths.data / f"{job_id}.grandchild").write_text(str(proc.pid), encoding="utf-8")
    time.sleep(120)


def test_runs_a_job_to_done(store: JobStore, video: Path, tmp_paths: AppPaths) -> None:
    job, _ = store.create(video)
    final = Worker(tmp_paths, poll_s=0.2, child_target=child_ok).run_once()
    assert final is not None and final.id == job.id and final.status is JobStatus.DONE
    assert final.shot_count == 1 and final.worker_pid is None


def test_idle_when_nothing_queued(tmp_paths: AppPaths, store: JobStore) -> None:
    assert Worker(tmp_paths, poll_s=0.2, child_target=child_ok).run_once() is None


def test_child_crash_marks_job_failed(store: JobStore, video: Path, tmp_paths: AppPaths) -> None:
    store.create(video)
    final = Worker(tmp_paths, poll_s=0.2, child_target=child_dies).run_once()
    assert final is not None and final.status is JobStatus.FAILED and final.error_code == "worker_crashed"


def test_cancel_stops_child_and_grandchild_within_10s(
    store: JobStore, video: Path, tmp_paths: AppPaths
) -> None:
    job, _ = store.create(video)
    result: list[object] = []
    t = threading.Thread(
        target=lambda: result.append(
            Worker(tmp_paths, poll_s=0.2, child_target=child_hangs_with_grandchild).run_once()
        )
    )
    t.start()
    marker = tmp_paths.data / f"{job.id}.grandchild"
    deadline = time.monotonic() + 30
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    grandchild = int(marker.read_text(encoding="utf-8"))
    started = time.monotonic()
    store.request_cancel(job.id)
    t.join(15)
    assert not t.is_alive()
    assert time.monotonic() - started < 10
    assert store.get(job.id).status is JobStatus.CANCELLED
    assert not psutil.pid_exists(grandchild) or psutil.Process(grandchild).status() == psutil.STATUS_ZOMBIE


def child_reports_stdin(job_id: str, paths: AppPaths) -> None:
    from rea_desktop.core.worker import _detach_from_terminal_ctrl_c

    _detach_from_terminal_ctrl_c()
    # A grandchild that reads stdin (like ffmpeg without -nostdin) must get EOF at once, never block.
    got = subprocess.run(
        [sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"],
        capture_output=True,
        text=True,
        timeout=10,
    ).stdout.strip()
    (paths.data / f"{job_id}.stdin").write_text(got, encoding="utf-8")
    child_ok(job_id, paths)


def test_job_processes_never_read_the_terminal(store: JobStore, video: Path, tmp_paths: AppPaths) -> None:
    """Regression: launched from a terminal, ffmpeg in the job's background process group read the tty,
    got SIGTTIN and froze the job at 2% (found by the project owner on 20/11/2026)."""
    job, _ = store.create(video)
    final = Worker(tmp_paths, poll_s=0.2, child_target=child_reports_stdin).run_once()
    assert final is not None and final.status is JobStatus.DONE
    assert (tmp_paths.data / f"{job.id}.stdin").read_text(encoding="utf-8") == "''"
