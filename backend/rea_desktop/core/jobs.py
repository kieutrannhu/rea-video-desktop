"""Job lifecycle on top of jobs.db + one result folder per job (docs/03-data.md, sections 3, 4, 6, 8).

Several processes (the window and an MCP server started by Claude) may use the same database at once,
so every state change is a single conditional UPDATE or runs inside BEGIN IMMEDIATE.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil
from send2trash import send2trash

from rea_desktop import __version__
from rea_desktop.adapters.rea import CORE_COMMIT
from rea_desktop.core.db import connect
from rea_desktop.core.errors import InvalidJobStateError, JobNotFoundError, VideoNotFoundError
from rea_desktop.core.fileio import write_text_atomic
from rea_desktop.core.models import AnalysisSummary, Job, JobKind, JobOptions, JobStatus, utc_now
from rea_desktop.core.paths import AppPaths

log = logging.getLogger(__name__)

FINGERPRINT_BYTES = 64 << 20  # same 64 MB head the core hashes
STALE_AFTER_S = 60.0
JOB_JSON = "job.json"

_JSON_COLUMNS = {"options", "made_summary"}
_BOOL_COLUMNS = {"cancel_requested", "vlm_used"}


def fingerprint(path: Path) -> str:
    h = hashlib.sha256()
    remaining = FINGERPRINT_BYTES
    with path.open("rb") as f:
        while remaining > 0 and (chunk := f.read(min(1 << 20, remaining))):
            h.update(chunk)
            remaining -= len(chunk)
    return h.hexdigest()


def _row_to_job(row: sqlite3.Row) -> Job:
    data: dict[str, Any] = dict(row)
    for col in _JSON_COLUMNS:
        if data[col] is not None:
            data[col] = json.loads(data[col])
    for col in _BOOL_COLUMNS:
        data[col] = bool(data[col])
    return Job.model_validate(data)


def _job_to_row(job: Job) -> dict[str, Any]:
    data = job.model_dump(mode="json")
    for col in _JSON_COLUMNS:
        if data[col] is not None:
            data[col] = json.dumps(data[col], ensure_ascii=False)
    for col in _BOOL_COLUMNS:
        data[col] = int(data[col])
    return data


def _age_s(iso: str | None) -> float:
    if not iso:
        return float("inf")
    return (datetime.now(UTC) - datetime.fromisoformat(iso)).total_seconds()


def dir_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


class JobStore:
    def __init__(self, paths: AppPaths) -> None:
        self.paths = paths
        self.conn = connect(paths.jobs_db)
        paths.jobs_dir.mkdir(parents=True, exist_ok=True)

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    # ---- reading ----------------------------------------------------------------------------------

    def job_dir(self, job_id: str) -> Path:
        return self.paths.jobs_dir / job_id

    def get(self, job_id: str) -> Job:
        row = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise JobNotFoundError(f"Không có job {job_id}.")
        return _row_to_job(row)

    def list(self, limit: int = 50, offset: int = 0, name_like: str | None = None) -> list[Job]:
        if name_like:
            rows = self.conn.execute(
                "SELECT * FROM jobs WHERE video_name LIKE ? ESCAPE '\\' ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (f"%{_escape_like(name_like)}%", limit, offset),
            )
        else:
            rows = self.conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)
            )
        return [_row_to_job(r) for r in rows]

    def find_done_by_fingerprint(
        self,
        fp: str,
        kind: JobKind = JobKind.ANALYZE,
        size: int | None = None,
        options: JobOptions | None = None,
        statuses: tuple[JobStatus, ...] = (JobStatus.DONE,),
    ) -> Job | None:
        """The latest finished job of the same video. With size / options given, only one of the same file
        size (the fingerprint covers the first 64 MB) and the same VLM / language choice counts."""
        marks = ", ".join("?" for _ in statuses)
        rows = self.conn.execute(
            f"SELECT * FROM jobs WHERE video_fingerprint = ? AND kind = ? AND status IN ({marks}) "
            "ORDER BY created_at DESC",
            (fp, kind.value, *(st.value for st in statuses)),
        ).fetchall()
        for row in rows:
            job = _row_to_job(row)
            if size is not None and job.video_size != size:
                continue
            if options is not None and (job.options.use_vlm, job.options.lang) != (
                options.use_vlm,
                options.lang,
            ):
                continue
            return job
        return None

    # ---- creating ---------------------------------------------------------------------------------

    def create(
        self,
        video: Path,
        options: JobOptions | None = None,
        kind: JobKind = JobKind.ANALYZE,
        force: bool = False,
    ) -> tuple[Job, bool]:
        """Queue a job. Returns (job, created). With force=False an earlier finished analysis of the same
        video (same fingerprint) is returned instead, and created is False."""
        video = video.expanduser().resolve()
        if not video.is_file():
            raise VideoNotFoundError(f"Không tìm thấy file video: {video}")
        fp = fingerprint(video)
        st = video.stat()
        if (
            not force
            and (old := self.find_done_by_fingerprint(fp, kind, st.st_size, options or JobOptions()))
            is not None
        ):
            return old, False
        # The same video already waiting or being analysed (a double click, an AI retrying the call):
        # return that job instead of queuing a second full analysis. force=True (an explicit
        # "analyse again") always queues a new one.
        busy = (
            None
            if force
            else self.find_done_by_fingerprint(
                fp, kind, st.st_size, options or JobOptions(), (JobStatus.QUEUED, JobStatus.RUNNING)
            )
        )
        if busy is not None:
            return busy, False
        job = Job(
            id=str(uuid.uuid4()),
            kind=kind,
            video_path=str(video),
            video_name=video.name,
            video_size=st.st_size,
            video_mtime=st.st_mtime,
            video_fingerprint=fp,
            options=options or JobOptions(),
            core_version=CORE_COMMIT[:7],
            app_version=__version__,
            created_at=utc_now(),
        )
        row = _job_to_row(job)
        cols = ", ".join(row)
        marks = ", ".join(f":{c}" for c in row)
        with self._write() as c:
            c.execute(f"INSERT INTO jobs ({cols}) VALUES ({marks})", row)
        self.job_dir(job.id).mkdir(parents=True, exist_ok=True)
        self.write_job_json(job)
        return job, True

    # ---- worker side ------------------------------------------------------------------------------

    def claim_next(self, pid: int, max_running: int, only_id: str | None = None) -> Job | None:
        """Atomically take the oldest queued job (or exactly `only_id`, if given and still queued),
        provided fewer than max_running jobs run on this machine."""
        now = utc_now()
        with self._write() as c:
            running = c.execute("SELECT COUNT(*) FROM jobs WHERE status = 'running'").fetchone()[0]
            if running >= max_running:
                return None
            if only_id is not None:
                row = c.execute(
                    "SELECT id FROM jobs WHERE id = ? AND status = 'queued'", (only_id,)
                ).fetchone()
            else:
                row = c.execute(
                    "SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at, rowid LIMIT 1"
                ).fetchone()
            if row is None:
                return None
            c.execute(
                "UPDATE jobs SET status = 'running', worker_pid = ?, started_at = ?, heartbeat_at = ?, "
                "stage = 'starting' WHERE id = ? AND status = 'queued'",
                (pid, now, now, row["id"]),
            )
        job = self.get(row["id"])
        self.write_job_json(job)
        return job

    def heartbeat(self, job_id: str, progress: float | None = None, stage: str | None = None) -> None:
        sets: list[str] = ["heartbeat_at = ?"]
        args: list[str | float] = [utc_now()]
        if progress is not None:
            sets.append("progress = MAX(progress, ?)")
            args.append(min(max(progress, 0.0), 1.0))
        if stage is not None:
            sets.append("stage = ?")
            args.append(stage)
        self.conn.execute(
            f"UPDATE jobs SET {', '.join(sets)} WHERE id = ? AND status = 'running'", (*args, job_id)
        )

    def is_cancel_requested(self, job_id: str) -> bool:
        row = self.conn.execute("SELECT cancel_requested FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return bool(row and row[0])

    def finish_done(self, job_id: str, summary: AnalysisSummary) -> Job:
        size = dir_size(self.job_dir(job_id))
        self.conn.execute(
            "UPDATE jobs SET status = 'done', finished_at = ?, progress = 1, stage = 'done', worker_pid = NULL, "
            "shot_count = ?, duration_s = COALESCE(?, duration_s), made_summary = ?, vlm_used = ?, "
            "result_bytes = ? WHERE id = ? AND status = 'running'",
            (
                utc_now(),
                summary.shot_count,
                summary.duration_s,
                json.dumps(summary.made_summary),
                int(summary.vlm_used),
                size,
                job_id,
            ),
        )
        return self._after_change(job_id)

    def mark_reviewed(self, job_id: str, reviewer: str, summary: AnalysisSummary) -> Job:
        """Record an image review on a finished job; labels can change, so the summary is refreshed."""
        self.conn.execute(
            "UPDATE jobs SET reviewed_by = ?, reviewed_at = ?, shot_count = ?, made_summary = ?, "
            "vlm_used = MAX(vlm_used, ?), result_bytes = ? WHERE id = ? AND status = 'done'",
            (
                reviewer,
                utc_now(),
                summary.shot_count,
                json.dumps(summary.made_summary),
                int(summary.vlm_used),
                dir_size(self.job_dir(job_id)),
                job_id,
            ),
        )
        return self._after_change(job_id)

    def finish_failed(self, job_id: str, code: str, message: str) -> Job:
        self.conn.execute(
            "UPDATE jobs SET status = 'failed', finished_at = ?, worker_pid = NULL, error_code = ?, "
            "error_message = ? WHERE id = ? AND status IN ('queued', 'running')",
            (utc_now(), code, message, job_id),
        )
        return self._after_change(job_id)

    def finish_cancelled(self, job_id: str) -> Job:
        self.conn.execute(
            "UPDATE jobs SET status = 'cancelled', finished_at = ?, worker_pid = NULL "
            "WHERE id = ? AND status IN ('queued', 'running')",
            (utc_now(), job_id),
        )
        return self._after_change(job_id)

    def _after_change(self, job_id: str) -> Job:
        job = self.get(job_id)
        self.write_job_json(job)
        return job

    # ---- user actions -----------------------------------------------------------------------------

    def request_cancel(self, job_id: str) -> Job:
        """Queued jobs are cancelled at once; running ones get a flag the worker polls.

        The queued case is one conditional UPDATE: a worker in the other process may claim the job at the
        same moment, and then it must get the flag instead of being marked cancelled while it runs."""
        cur = self.conn.execute(
            "UPDATE jobs SET status = 'cancelled', finished_at = ?, worker_pid = NULL "
            "WHERE id = ? AND status = 'queued'",
            (utc_now(), job_id),
        )
        if cur.rowcount:
            return self._after_change(job_id)
        job = self.get(job_id)
        if job.status is JobStatus.RUNNING:
            self.conn.execute("UPDATE jobs SET cancel_requested = 1 WHERE id = ?", (job_id,))
            return self.get(job_id)
        raise InvalidJobStateError(f"Job đã kết thúc ({job.status.value}), không huỷ được.")

    def delete(self, job_id: str, retries: int = 5) -> None:
        """Move the result folder to the OS Trash, then drop the row. The original video is never touched."""
        self.get(job_id)  # JobNotFoundError for an unknown id
        # Conditional, so a job claimed by the other process a moment ago is not deleted under its worker.
        # The row goes first: if the folder cannot be trashed, the next start rebuilds the row from job.json.
        cur = self.conn.execute("DELETE FROM jobs WHERE id = ? AND status != 'running'", (job_id,))
        if not cur.rowcount:
            raise InvalidJobStateError("Video này đang được phân tích. Hãy huỷ trước khi xoá.")
        folder = self.job_dir(job_id)
        if folder.exists():
            for attempt in range(retries):
                try:
                    send2trash(folder)
                    break
                except OSError:  # Windows: a file is still open somewhere
                    if attempt == retries - 1:
                        raise
                    time.sleep(0.5 * (attempt + 1))

    # ---- recovery ---------------------------------------------------------------------------------

    def mark_stale(self, max_age_s: float = STALE_AFTER_S) -> list[str]:
        """Running jobs whose worker stopped sending heartbeats (crash, power loss) become failed."""
        rows = self.conn.execute(
            "SELECT id, heartbeat_at, worker_pid FROM jobs WHERE status = 'running'"
        ).fetchall()
        # After sleep / a clock jump the heartbeat is old although the analysis is still running: a live
        # analysis process (same computer) means the job is not lost.
        stale = [
            r["id"]
            for r in rows
            if _age_s(r["heartbeat_at"]) > max_age_s
            and not (r["worker_pid"] and psutil.pid_exists(r["worker_pid"]))
        ]
        for job_id in stale:
            self.finish_failed(
                job_id,
                "worker_lost",
                "Việc phân tích bị dừng giữa chừng (app bị tắt hoặc máy tắt). Hãy chạy lại.",
            )
        return stale

    def write_job_json(self, job: Job) -> None:
        write_text_atomic(self.job_dir(job.id) / JOB_JSON, job.model_dump_json(indent=2))

    def rebuild_from_job_json(self) -> int:
        """Re-create rows from jobs/*/job.json (lost or damaged jobs.db). Returns the number restored."""
        restored = 0
        for f in sorted(self.paths.jobs_dir.glob(f"*/{JOB_JSON}")):
            try:
                job = Job.model_validate_json(f.read_text(encoding="utf-8"))
            except ValueError:
                log.warning("skipping unreadable %s", f)
                continue
            if job.status is JobStatus.RUNNING or job.status is JobStatus.QUEUED:
                job = job.model_copy(
                    update={
                        "status": JobStatus.FAILED,
                        "error_code": "worker_lost",
                        "error_message": "Việc phân tích chưa xong khi dựng lại lịch sử. Hãy chạy lại.",
                        "worker_pid": None,
                    }
                )
            row = _job_to_row(job)
            cols = ", ".join(row)
            marks = ", ".join(f":{c}" for c in row)
            with self._write() as c:
                c.execute(f"INSERT OR REPLACE INTO jobs ({cols}) VALUES ({marks})", row)
            restored += 1
        return restored

    def remove_partial_results(self, job_id: str) -> None:
        """Clear a failed / cancelled run's output but keep job.json."""
        folder = self.job_dir(job_id)
        for child in folder.iterdir() if folder.exists() else []:
            if child.name == JOB_JSON:
                continue
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
