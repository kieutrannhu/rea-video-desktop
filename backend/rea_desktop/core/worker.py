"""Runs queued jobs. The core runs in a separate process per job so it can be cancelled (with its ffmpeg
children) and a native crash cannot take down the window or the MCP server (rules: architecture.md).

    supervisor (thread in the app / MCP process)          child process (spawn)
    claim_next ─► start child ───────────────────────────► run_analysis ─► finish_done / finish_failed
      every second: heartbeat, check cancel flag            progress heartbeats (throttled)
      cancel ─► kill process tree ─► finish_cancelled
      child exited but job still running ─► finish_failed(worker_crashed)
"""

from __future__ import annotations

import contextlib
import logging
import multiprocessing
import os
import signal
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

import psutil

from rea_desktop.core.errors import ReaDesktopError, VideoNotFoundError
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary, Job, JobKind, JobStatus
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.proc import put_ffmpeg_first_on_path

log = logging.getLogger(__name__)

ANALYSIS_LOG = "analysis.log"
PROGRESS_EVERY_S = 1.0
KILL_GRACE_S = 5.0


# ---- child process -------------------------------------------------------------------------------


def _error_for(exc: BaseException) -> tuple[str, str]:
    if isinstance(exc, ReaDesktopError):
        return exc.code, exc.message
    text = str(exc)
    if "ffprobe failed" in text or "moov atom not found" in text or "Invalid data found" in text:
        return "video_unreadable", (
            "Không đọc được video này. File có thể bị hỏng hoặc dùng định dạng lạ. "
            "Thử xuất lại sang mp4 (H.264) rồi phân tích lại."
        )
    if "ffmpeg" in text:
        return (
            "core_failed",
            "Lõi phân tích gặp lỗi khi xử lý hình ảnh của video (ffmpeg). Xem chi tiết kỹ thuật.",
        )
    return "core_failed", "Lõi phân tích gặp lỗi không mong đợi. Xem chi tiết kỹ thuật."


def run_job_child(job_id: str, paths: AppPaths) -> None:
    """Entry point of the child process: run one job to the end and record the result."""
    _detach_from_terminal_ctrl_c()
    from rea_desktop.core.net import prefer_ipv4_first
    from rea_desktop.core.proc import ensure_std_streams, hide_child_windows

    ensure_std_streams()
    hide_child_windows()  # spawned from a plain interpreter (`uv run`), main() did not run here

    prefer_ipv4_first()  # a spawned child starts fresh: model downloads and VLM calls go through here
    store = JobStore(paths)
    out = store.job_dir(job_id)
    out.mkdir(parents=True, exist_ok=True)
    log_file = out / ANALYSIS_LOG
    try:
        from rea_desktop.adapters.rea import read_summary, run_analysis

        job = store.get(job_id)
        video = Path(job.video_path)
        if not video.is_file():
            raise VideoNotFoundError(f"Không còn thấy video gốc ở {video}. File đã bị chuyển hoặc xoá?")
        os.environ["REA_VIDEO_MODELS"] = str(paths.models_dir)
        put_ffmpeg_first_on_path()
        if job.options.use_vlm:
            from rea_desktop.core.vlm import vlm_env

            os.environ.update(vlm_env(paths))  # this child process only; the key never touches disk

        last_time, last_stage = 0.0, ""

        def on_progress(progress: float, stage: str) -> None:
            # Throttle repeated updates within a stage, but never drop a stage change: several stages
            # can start within the same second (short videos) and the screen must show the latest one.
            nonlocal last_time, last_stage
            now = time.monotonic()
            if stage != last_stage or now - last_time >= PROGRESS_EVERY_S or progress >= 0.98:
                last_time, last_stage = now, stage
                store.heartbeat(job_id, progress, stage)

        if job.kind is not JobKind.ANALYZE:
            raise ReaDesktopError("Loại việc này chưa được hỗ trợ.", code="unsupported_kind")
        run_analysis(
            video,
            out,
            lang=job.options.lang,
            use_vlm=job.options.use_vlm,
            ocr=job.options.ocr,
            asr=job.options.asr,
            on_progress=on_progress,
            log_file=log_file,
        )
        store.finish_done(job_id, AnalysisSummary.model_validate(read_summary(out)))
    except BaseException as exc:  # record every failure on the job, then let the process end
        with log_file.open("a", encoding="utf-8") as f:
            f.write("\n" + "".join(traceback.format_exception(exc)))
        # A cancel can make ffmpeg (and so the core) fail first; the supervisor records it as cancelled.
        if not store.is_cancel_requested(job_id):
            code, message = _error_for(exc)
            store.finish_failed(job_id, code, message)
    finally:
        store.close()


def _detach_from_terminal_ctrl_c() -> None:
    """Ctrl+C in a terminal signals the whole foreground process group. The child (and the ffmpeg it
    starts) must not die from it: the parent turns Ctrl+C into a proper cancel instead."""
    if sys.platform != "win32":
        with contextlib.suppress(OSError):
            os.setpgid(0, 0)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # Our own process group is a *background* group of the terminal. Any read from the terminal there
    # (ffmpeg reads stdin for its interactive keys unless given -nostdin) gets SIGTTIN and the whole job
    # freezes. The job never needs input, so stdin becomes /dev/null for this process and every child.
    devnull = os.open(os.devnull, os.O_RDONLY)
    os.dup2(devnull, 0)
    os.close(devnull)


# ---- supervisor ----------------------------------------------------------------------------------


def kill_tree(pid: int, grace_s: float = KILL_GRACE_S) -> None:
    """Terminate a process and all its children (ffmpeg included): polite first, then forced."""
    try:
        root = psutil.Process(pid)
    except psutil.NoSuchProcess:
        return
    procs = [*root.children(recursive=True), root]
    for p in procs:
        with contextlib.suppress(psutil.NoSuchProcess):
            p.terminate()
    _, alive = psutil.wait_procs(procs, timeout=grace_s)
    for p in alive:
        with contextlib.suppress(psutil.NoSuchProcess):
            p.kill()
    psutil.wait_procs(alive, timeout=grace_s)


class Worker:
    def __init__(
        self,
        paths: AppPaths,
        max_running: Callable[[], int] = lambda: 1,
        poll_s: float = 1.0,
        child_target: Callable[[str, AppPaths], None] = run_job_child,
        only_job_id: str | None = None,
    ) -> None:
        self.paths = paths
        self.max_running = max_running
        self.poll_s = poll_s
        self.child_target = child_target
        self.only_job_id = only_job_id  # the CLI runs its own job only, never someone else's queue
        self.current_job_id: str | None = None  # job being supervised right now, if any
        self.ctx = multiprocessing.get_context("spawn")

    def run_once(self) -> Job | None:
        """Claim one queued job and supervise it to the end. Returns the finished job, or None if idle."""
        store = JobStore(self.paths)
        try:
            store.mark_stale()
            job = store.claim_next(os.getpid(), self.max_running(), only_id=self.only_job_id)
            if job is None:
                return None
            self.current_job_id = job.id
            try:
                return self._supervise(store, job)
            finally:
                self.current_job_id = None
        finally:
            store.close()

    def _supervise(self, store: JobStore, job: Job) -> Job:
        child = self.ctx.Process(
            target=self.child_target, args=(job.id, self.paths), name=f"job-{job.id[:8]}"
        )
        child.start()
        assert child.pid is not None
        store.conn.execute("UPDATE jobs SET worker_pid = ? WHERE id = ?", (child.pid, job.id))
        while True:
            child.join(self.poll_s)
            if not child.is_alive():
                break
            store.heartbeat(job.id)
            if store.is_cancel_requested(job.id):
                log.info("cancelling job %s", job.id)
                kill_tree(child.pid)
                child.join(KILL_GRACE_S)
                store.finish_cancelled(job.id)
                store.remove_partial_results(job.id)
                return store.get(job.id)
        final = store.get(job.id)
        if final.status is JobStatus.RUNNING and final.cancel_requested:  # child stopped on the cancel
            store.finish_cancelled(job.id)
            store.remove_partial_results(job.id)
            return store.get(job.id)
        if final.status is JobStatus.RUNNING:  # child died without recording a result
            final = store.finish_failed(
                job.id,
                "worker_crashed",
                f"Tiến trình phân tích dừng đột ngột (mã thoát {child.exitcode}). Hãy thử lại.",
            )
        return final

    def run_forever(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                if self.run_once() is None:
                    stop.wait(self.poll_s)
            except Exception:
                log.exception("worker loop error")
                stop.wait(self.poll_s * 5)


# ---- running in the background of the window or the MCP server ----------------------------------------

SHUTDOWN_WAIT_S = 15.0


class BackgroundWorker:
    """A Worker on a daemon thread. stop() cancels the analysis this process was running (closing the
    window or the AI client must not leave a half-finished job marked as running)."""

    def __init__(self, paths: AppPaths, max_running: Callable[[], int] = lambda: 1) -> None:
        self.paths = paths
        self.worker = Worker(paths, max_running=max_running)
        self.stop_event = threading.Event()
        self.thread = threading.Thread(
            target=self.worker.run_forever, args=(self.stop_event,), name="worker", daemon=True
        )

    def start(self) -> BackgroundWorker:
        self.thread.start()
        return self

    def stop(self, wait_s: float = SHUTDOWN_WAIT_S) -> None:
        self.stop_event.set()
        job_id = self.worker.current_job_id
        if job_id is not None:
            store = JobStore(self.paths)
            try:
                store.request_cancel(job_id)
            except ReaDesktopError:  # finished between the check and the call
                pass
            finally:
                store.close()
        self.thread.join(wait_s)
