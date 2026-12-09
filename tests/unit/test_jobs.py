from __future__ import annotations

import multiprocessing
import os
from pathlib import Path

import pytest

from rea_desktop.core import jobs as jobs_mod
from rea_desktop.core.errors import InvalidJobStateError, VideoNotFoundError
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary, JobStatus
from rea_desktop.core.paths import AppPaths


def _done(store: JobStore, video: Path) -> str:
    job, _ = store.create(video)
    store.claim_next(pid=1, max_running=1)
    store.finish_done(
        job.id, AnalysisSummary(shot_count=3, made_summary={"live_action": 1.0}, vlm_used=False)
    )
    return job.id


def test_create_with_vietnamese_path(store: JobStore, video: Path) -> None:
    job, created = store.create(video)
    assert created and job.status is JobStatus.QUEUED
    assert job.video_name == "Video quảng cáo nước ép.mp4"
    assert (store.job_dir(job.id) / "job.json").is_file()
    assert store.get(job.id) == job


def test_missing_video(store: JobStore, tmp_path: Path) -> None:
    with pytest.raises(VideoNotFoundError):
        store.create(tmp_path / "không có.mp4")


def test_duplicate_video_returns_finished_job(store: JobStore, video: Path, tmp_path: Path) -> None:
    first = _done(store, video)
    renamed = tmp_path / "đổi tên.mp4"
    renamed.write_bytes(video.read_bytes())
    again, created = store.create(renamed)
    assert not created and again.id == first
    forced, created = store.create(renamed, force=True)
    assert created and forced.id != first


def test_claim_respects_limit_and_order(store: JobStore, video: Path) -> None:
    a, _ = store.create(video, force=True)
    b, _ = store.create(video, force=True)
    got = store.claim_next(pid=1, max_running=1)
    assert got is not None and got.id == a.id and got.status is JobStatus.RUNNING
    assert store.claim_next(pid=2, max_running=1) is None
    got2 = store.claim_next(pid=2, max_running=2)
    assert got2 is not None and got2.id == b.id


def _claim_all(paths: AppPaths, out: multiprocessing.Queue) -> None:  # type: ignore[type-arg]
    s = JobStore(paths)
    while (job := s.claim_next(pid=0, max_running=100)) is not None:
        out.put(job.id)
    s.close()


def test_two_processes_never_claim_the_same_job(store: JobStore, video: Path, tmp_paths: AppPaths) -> None:
    ids = {store.create(video, force=True)[0].id for _ in range(30)}
    ctx = multiprocessing.get_context("spawn")
    q = ctx.Queue()
    procs = [ctx.Process(target=_claim_all, args=(tmp_paths, q)) for _ in range(3)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(60)
    claimed = [q.get(timeout=5) for _ in range(len(ids))]
    assert sorted(claimed) == sorted(ids)  # every job exactly once


def test_cancel_queued_and_running(store: JobStore, video: Path) -> None:
    a, _ = store.create(video, force=True)
    b, _ = store.create(video, force=True)
    store.claim_next(pid=1, max_running=1)
    running = store.request_cancel(a.id)
    assert running.status is JobStatus.RUNNING and running.cancel_requested
    assert store.request_cancel(b.id).status is JobStatus.CANCELLED
    with pytest.raises(InvalidJobStateError):
        store.request_cancel(b.id)


def _dead_pid() -> int:
    import subprocess
    import sys

    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_stale_running_job_becomes_failed(store: JobStore, video: Path) -> None:
    job, _ = store.create(video)
    store.claim_next(pid=_dead_pid(), max_running=1)
    store.conn.execute("UPDATE jobs SET heartbeat_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (job.id,))
    assert store.mark_stale() == [job.id]
    got = store.get(job.id)
    assert got.status is JobStatus.FAILED and got.error_code == "worker_lost"


def test_progress_only_moves_forward(store: JobStore, video: Path) -> None:
    job, _ = store.create(video)
    store.claim_next(pid=1, max_running=1)
    store.heartbeat(job.id, 0.5, "classify")
    store.heartbeat(job.id, 0.3, "classify")
    assert store.get(job.id).progress == 0.5


def test_rebuild_history_from_job_json(tmp_paths: AppPaths, video: Path) -> None:
    s = JobStore(tmp_paths)
    done = _done(s, video)
    queued, _ = s.create(video, force=True)
    s.close()
    tmp_paths.jobs_db.unlink()
    for extra in tmp_paths.data.glob("jobs.db-*"):
        extra.unlink()
    s = JobStore(tmp_paths)
    assert s.list() == []
    assert s.rebuild_from_job_json() == 2
    assert s.get(done).status is JobStatus.DONE and s.get(done).shot_count == 3
    assert s.get(queued.id).status is JobStatus.FAILED  # unfinished work is not resumed
    s.close()


def test_delete_moves_folder_to_trash(store: JobStore, video: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    trashed: list[Path] = []
    monkeypatch.setattr(jobs_mod, "send2trash", lambda p: trashed.append(Path(p)))
    job_id = _done(store, video)
    store.delete(job_id)
    assert trashed == [store.job_dir(job_id)]
    assert store.list() == []
    assert video.is_file()  # the original video is never touched


def test_cannot_delete_running(store: JobStore, video: Path) -> None:
    job, _ = store.create(video)
    store.claim_next(pid=1, max_running=1)
    with pytest.raises(InvalidJobStateError):
        store.delete(job.id)


def test_search_by_name_escapes_wildcards(store: JobStore, video: Path) -> None:
    store.create(video)
    assert len(store.list(name_like="nước ép")) == 1
    assert store.list(name_like="%") == []


def test_concurrent_job_json_writes(store: JobStore, video: Path) -> None:
    """Regression: writers shared one 'job.json.tmp' name and renamed each other's file away
    (FileNotFoundError seen in the Playwright run on 20/11/2026)."""
    import threading

    job, _ = store.create(video)
    errors: list[BaseException] = []

    def write() -> None:
        try:
            for _ in range(50):
                store.write_job_json(job)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=write) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    assert not list(store.job_dir(job.id).glob("*.tmp"))


def test_old_heartbeat_with_live_analysis_process_is_not_failed(store: JobStore, video: Path) -> None:
    """After the laptop sleeps, heartbeats are minutes old although the analysis is still running."""
    job, _ = store.create(video)
    store.claim_next(pid=os.getpid(), max_running=1)
    store.conn.execute(
        "UPDATE jobs SET heartbeat_at = '2000-01-01T00:00:00+00:00', worker_pid = ? WHERE id = ?",
        (os.getpid(), job.id),
    )
    assert store.mark_stale() == []


def test_cancel_of_a_job_claimed_meanwhile_sets_the_flag(store: JobStore, video: Path) -> None:
    job, _ = store.create(video)
    store.claim_next(pid=os.getpid(), max_running=1)  # the other process claimed it a moment ago
    got = store.request_cancel(job.id)
    assert got.status is JobStatus.RUNNING and got.cancel_requested


def test_running_job_is_not_deleted(store: JobStore, video: Path) -> None:
    job, _ = store.create(video)
    store.claim_next(pid=os.getpid(), max_running=1)
    with pytest.raises(InvalidJobStateError):
        store.delete(job.id)
    assert store.get(job.id).status is JobStatus.RUNNING


def test_earlier_result_reused_only_for_same_size_and_choices(store: JobStore, video: Path) -> None:
    from rea_desktop.core.models import JobOptions

    job, _ = store.create(video)
    store.claim_next(pid=os.getpid(), max_running=1)
    store.finish_done(job.id, AnalysisSummary(shot_count=1, made_summary={}, vlm_used=False))
    assert store.create(video) == (store.get(job.id), False)
    vlm_job, created = store.create(video, JobOptions(use_vlm=True))
    assert created and vlm_job.id != job.id
    zh_job, created = store.create(video, JobOptions(lang="zh"))
    assert created and zh_job.id != job.id


def test_same_video_already_queued_is_not_queued_twice(store: JobStore, video: Path) -> None:
    """A double click on Analyze, or an AI retrying analyze_video, must not start a second analysis."""
    first, created = store.create(video)
    assert created
    assert store.create(video) == (first, False)
