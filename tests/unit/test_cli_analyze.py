"""`rea-desktop analyze` with fake job children (no core). Children live in test_worker (spawn needs them
importable at module level)."""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from pathlib import Path

import pytest

from rea_desktop.cli import EXIT_CANCELLED, EXIT_FAILED, EXIT_OK, EXIT_USAGE, build_parser, run_analyze
from rea_desktop.core.models import Job, JobOptions, JobStatus
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.runner import ForegroundJob
from rea_desktop.core.worker import Worker
from tests.unit.test_worker import child_dies, child_hangs_with_grandchild, child_ok


def _runner(paths: AppPaths, child: Callable[[str, AppPaths], None]) -> Callable[[], ForegroundJob]:
    return lambda: ForegroundJob(
        paths, worker_factory=lambda p, job_id: Worker(p, poll_s=0.2, child_target=child, only_job_id=job_id)
    )


def _run(argv: list[str], make: Callable[[], ForegroundJob]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run_analyze(build_parser().parse_args(["analyze", *argv]), make, out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def test_done_prints_summary_and_paths(tmp_paths: AppPaths, video: Path) -> None:
    code, out, err = _run([str(video)], _runner(tmp_paths, child_ok))
    assert code == EXIT_OK
    assert "Đang phân tích: Video quảng cáo nước ép.mp4" in err
    assert "✓ Xong" in out and "1 cảnh" in out and "AI tạo 100%" in out
    assert "report.html" in out and "VIDEO.md" in out
    assert "Prompt từng cảnh: chưa có" in out


def test_json_output(tmp_paths: AppPaths, video: Path) -> None:
    code, out, _ = _run([str(video), "--json"], _runner(tmp_paths, child_ok))
    assert code == EXIT_OK
    job = Job.model_validate(json.loads(out))
    assert job.status is JobStatus.DONE and job.shot_count == 1


def test_same_video_is_not_analyzed_twice_unless_forced(tmp_paths: AppPaths, video: Path) -> None:
    make = _runner(tmp_paths, child_ok)
    _, first, _ = _run([str(video), "--json"], make)
    code, out, err = _run([str(video), "--json"], make)
    assert code == EXIT_OK and "--force" in err
    assert json.loads(out)["id"] == json.loads(first)["id"]
    _, forced, _ = _run([str(video), "--json", "--force"], make)
    assert json.loads(forced)["id"] != json.loads(first)["id"]


def test_missing_file(tmp_paths: AppPaths, tmp_path: Path) -> None:
    code, _, err = _run([str(tmp_path / "không có.mp4")], _runner(tmp_paths, child_ok))
    assert code == EXIT_USAGE and "Không tìm thấy file video" in err


def test_failure_exit_code_and_message(tmp_paths: AppPaths, video: Path) -> None:
    code, _, err = _run([str(video)], _runner(tmp_paths, child_dies))
    assert code == EXIT_FAILED
    assert "Không phân tích xong" in err and "analysis.log" in err


def test_vlm_requires_configuration(
    tmp_paths: AppPaths, video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for k in ("REA_VLM_BASE_URL", "REA_VLM_API_KEY", "REA_VLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    code, _, err = _run([str(video), "--vlm"], _runner(tmp_paths, child_ok))
    assert code == EXIT_USAGE and "Chưa cấu hình VLM" in err


class _CtrlCWhenRunning(ForegroundJob):
    """Simulates the user pressing Ctrl+C once the job is running."""

    pressed = False

    def wait(
        self, job_id: str, on_update: Callable[[Job], None] = lambda _j: None, poll_s: float = 0.5
    ) -> Job:
        def maybe_interrupt(job: Job) -> None:
            on_update(job)
            if not self.pressed and job.status is JobStatus.RUNNING and job.worker_pid:
                self.pressed = True
                raise KeyboardInterrupt

        return super().wait(job_id, maybe_interrupt, poll_s=0.2)


def test_ctrl_c_cancels_the_job(tmp_paths: AppPaths, video: Path) -> None:
    def make() -> ForegroundJob:
        return _CtrlCWhenRunning(
            tmp_paths,
            worker_factory=lambda p, job_id: Worker(
                p, poll_s=0.2, child_target=child_hangs_with_grandchild, only_job_id=job_id
            ),
        )

    code, _, err = _run([str(video)], make)
    assert code == EXIT_CANCELLED
    assert "Đang huỷ" in err and "Đã huỷ" in err


def test_cli_worker_never_takes_other_jobs(tmp_paths: AppPaths, video: Path, tmp_path: Path) -> None:
    other = tmp_path / "của app.mp4"
    other.write_bytes(b"other video bytes")
    runner = _runner(tmp_paths, child_ok)()
    queued_by_app, _ = runner.submit(other, JobOptions())
    runner.close()
    code, _, _ = _run([str(video)], _runner(tmp_paths, child_ok))
    assert code == EXIT_OK
    check = _runner(tmp_paths, child_ok)()
    assert check.store.get(queued_by_app.id).status is JobStatus.QUEUED
    check.close()
