"""Worker supervision with fake children (no core, no ffmpeg). Child targets must be module-level (spawn)."""

from __future__ import annotations

import contextlib
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest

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


def child_done_then_lingers(job_id: str, paths: AppPaths) -> None:
    # Stands in for the core finishing, then the interpreter taking a while to shut down (torch etc.).
    s = JobStore(paths)
    (s.job_dir(job_id) / "report.html").write_text("result", encoding="utf-8")
    s.finish_done(job_id, AnalysisSummary(shot_count=1, made_summary={}, vlm_used=False))
    s.close()
    time.sleep(3)


def test_cancel_after_finish_keeps_the_results(store: JobStore, video: Path, tmp_paths: AppPaths) -> None:
    """Regression: a cancel landing while the finished child was still exiting deleted the results."""
    job, _ = store.create(video)
    result: list[object] = []
    t = threading.Thread(
        target=lambda: result.append(
            Worker(tmp_paths, poll_s=0.2, child_target=child_done_then_lingers).run_once()
        )
    )
    t.start()
    deadline = time.monotonic() + 30
    while store.get(job.id).status is not JobStatus.DONE and time.monotonic() < deadline:
        time.sleep(0.1)
    store.conn.execute("UPDATE jobs SET cancel_requested = 1 WHERE id = ?", (job.id,))
    t.join(20)
    assert store.get(job.id).status is JobStatus.DONE
    assert (store.job_dir(job.id) / "report.html").is_file()


def test_supervisor_error_stops_the_analysis(
    store: JobStore, video: Path, tmp_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing may keep analysing with nobody watching (cancel would stop working)."""
    job, _ = store.create(video)

    def broken(self: JobStore, *a: object, **k: object) -> None:
        raise RuntimeError("disk I/O error")

    monkeypatch.setattr(JobStore, "heartbeat", broken)  # this process only; the spawned child is unaffected
    with pytest.raises(RuntimeError):
        Worker(tmp_paths, poll_s=0.2, child_target=child_hangs_with_grandchild).run_once()
    marker = tmp_paths.data / f"{job.id}.grandchild"
    if marker.exists():
        pid = int(marker.read_text(encoding="utf-8"))
        assert not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    assert store.get(job.id).status is JobStatus.FAILED


def test_kill_tree_catches_a_child_started_while_stopping(tmp_path: Path) -> None:
    """Bug seen on CI: a process starting ffmpeg right as we listed its children left that child running."""
    from rea_desktop.core.worker import kill_tree

    pids = tmp_path / "pids.txt"
    spawner = (
        "import subprocess, sys, time\n"
        "while True:\n"
        "    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"    open({str(pids)!r}, 'a').write(f'{{p.pid}}\\n')\n"
    )
    root = subprocess.Popen([sys.executable, "-c", spawner])
    deadline = time.monotonic() + 20
    while (not pids.exists() or len(pids.read_text().split()) < 3) and time.monotonic() < deadline:
        time.sleep(0.05)
    kill_tree(root.pid, grace_s=3)
    root.wait(5)
    time.sleep(0.5)
    left = [
        int(x)
        for x in pids.read_text().split()
        if psutil.pid_exists(int(x)) and psutil.Process(int(x)).status() != psutil.STATUS_ZOMBIE
    ]
    for pid in left:  # do not leave sleepers behind even when the test fails
        with contextlib.suppress(psutil.Error):
            psutil.Process(pid).kill()
    assert not left
