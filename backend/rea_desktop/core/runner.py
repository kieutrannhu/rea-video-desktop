"""Run one job and wait for it, for callers that want a result in the foreground (the CLI).

Only this job is run here (Worker(only_job_id=...)), so a terminal never picks up work queued by the
window or by Claude. The caller may turn Ctrl+C into `request_cancel` and keep waiting.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path

from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import Job, JobOptions
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.worker import Worker

WorkerFactory = Callable[[AppPaths, str], Worker]


def default_worker(paths: AppPaths, job_id: str) -> Worker:
    return Worker(paths, poll_s=0.5, only_job_id=job_id)


class ForegroundJob:
    def __init__(self, paths: AppPaths, worker_factory: WorkerFactory = default_worker) -> None:
        self.paths = paths
        self.store = JobStore(paths)
        self.worker_factory = worker_factory

    def close(self) -> None:
        self.store.close()

    def submit(self, video: Path, options: JobOptions, force: bool = False) -> tuple[Job, bool]:
        return self.store.create(video, options, force=force)

    def wait(
        self,
        job_id: str,
        on_update: Callable[[Job], None] = lambda _job: None,
        poll_s: float = 0.5,
    ) -> Job:
        """Run the job in a background thread and poll it until it finishes.

        KeyboardInterrupt from the caller's thread propagates; call cancel() and wait() again for a
        clean stop.
        """
        stop = threading.Event()
        worker = self.worker_factory(self.paths, job_id)
        thread = threading.Thread(target=worker.run_forever, args=(stop,), name="cli-worker", daemon=True)
        thread.start()
        try:
            while True:
                job = self.store.get(job_id)
                on_update(job)
                if job.status.finished:
                    return job
                time.sleep(poll_s)
        finally:
            stop.set()

    def cancel(self, job_id: str) -> Job:
        job = self.store.get(job_id)
        return job if job.status.finished else self.store.request_cancel(job_id)
