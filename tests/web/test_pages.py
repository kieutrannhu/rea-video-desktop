from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from rea_desktop.core import jobs as jobs_mod
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary, JobStatus
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.settings import load_settings
from rea_desktop.web.context import WebContext
from tests.web.conftest import HX, Opened


def _post(client: TestClient, url: str, body: str = "") -> Any:
    return client.post(url, content=body, headers={**HX, "Content-Type": "application/x-www-form-urlencoded"})


def _done(paths: AppPaths, video: Path, name_mix: dict[str, float] | None = None) -> str:
    s = JobStore(paths)
    job, _ = s.create(video, force=True)
    s.claim_next(pid=1, max_running=99, only_id=job.id)
    s.finish_done(
        job.id,
        AnalysisSummary(
            shot_count=7, made_summary=name_mix or {"live_action": 0.8, "ai_video": 0.2}, vlm_used=False
        ),
    )
    s.close()
    return job.id


def test_analyze_page_has_form_and_empty_recent(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert 'id="analyze-form"' in r.text and "Chưa có video nào" in r.text
    assert 'value="vlm" disabled' in r.text  # VLM not configured in tests


def test_submit_without_video_shows_message(client: TestClient) -> None:
    r = _post(client, "/jobs", "path=&prompt_mode=claude")
    assert r.status_code == 200 and "Chọn một video trước" in r.text


def test_submit_missing_file_shows_message(client: TestClient, tmp_path: Path) -> None:
    r = _post(client, "/jobs", f"path={tmp_path / 'không có.mp4'}&prompt_mode=claude")
    assert "Không tìm thấy file video" in r.text


def test_submit_vlm_when_not_configured_is_refused(client: TestClient, video: Path) -> None:
    r = _post(client, "/jobs", f"path={video}&prompt_mode=vlm")
    assert "Chưa cấu hình VLM" in r.text


def test_submit_creates_job_and_redirects_to_progress(
    client: TestClient, video: Path, tmp_paths: AppPaths
) -> None:
    r = _post(client, "/jobs", f"path={video}&prompt_mode=claude")
    assert r.status_code == 204
    url = r.headers["HX-Redirect"]
    page = client.get(url)
    assert page.status_code == 200
    assert "Video quảng cáo nước ép.mp4" in page.text and "Cắt cảnh" in page.text and "Huỷ" in page.text
    s = JobStore(tmp_paths)
    assert s.list()[0].status is JobStatus.QUEUED
    s.close()


def test_duplicate_asks_and_force_creates_new(client: TestClient, video: Path, tmp_paths: AppPaths) -> None:
    old = _done(tmp_paths, video)
    r = _post(client, "/jobs", f"path={video}&prompt_mode=claude")
    assert "đã được phân tích" in r.text and f"/jobs/{old}" in r.text
    r2 = _post(client, "/jobs", f"path={video}&prompt_mode=claude&force=1")
    assert r2.status_code == 204 and old not in r2.headers["HX-Redirect"]


def test_progress_partial_and_redirect_when_finished(
    client: TestClient, video: Path, tmp_paths: AppPaths
) -> None:
    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    s.heartbeat(job.id, 0.5, "classify")
    part = client.get(f"/jobs/{job.id}/progress", headers=HX)
    assert "50%" in part.text and "<b>Phân loại từng cảnh</b>" in part.text
    s.finish_done(job.id, AnalysisSummary(shot_count=3, made_summary={"ai_video": 1.0}, vlm_used=False))
    s.close()
    done = client.get(f"/jobs/{job.id}/progress", headers=HX)
    assert done.headers.get("HX-Redirect") == f"/jobs/{job.id}"
    result = client.get(f"/jobs/{job.id}")
    assert "3 cảnh" in result.text and "AI tạo 100%" in result.text


def test_cancel_running_job(client: TestClient, video: Path, tmp_paths: AppPaths) -> None:
    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    r = _post(client, f"/jobs/{job.id}/cancel")
    assert r.status_code == 204
    assert s.get(job.id).cancel_requested
    assert "Đang huỷ" in client.get(f"/jobs/{job.id}").text
    s.close()


def test_failed_job_shows_message_and_retry(client: TestClient, video: Path, tmp_paths: AppPaths) -> None:
    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.finish_failed(job.id, "video_unreadable", "Không đọc được video này.")
    s.close()
    page = client.get(f"/jobs/{job.id}")
    assert "Không phân tích xong" in page.text and "Không đọc được video này." in page.text
    r = _post(client, f"/jobs/{job.id}/retry")
    assert r.status_code == 204 and job.id not in r.headers["HX-Redirect"]


def test_history_lists_searches_and_empty_state(client: TestClient, video: Path, tmp_paths: AppPaths) -> None:
    assert "Chưa có video nào được phân tích" in client.get("/history").text
    _done(tmp_paths, video)
    page = client.get("/history")
    assert "Video quảng cáo nước ép.mp4" in page.text and "Xong" in page.text
    hit = client.get("/history?q=nước", headers={**HX, "HX-Target": "history-rows"})
    assert "Video quảng cáo" in hit.text and "<html" not in hit.text
    miss = client.get("/history?q=zzz", headers={**HX, "HX-Target": "history-rows"})
    assert "Không có video nào khớp" in miss.text


def test_delete_moves_to_trash_and_keeps_video(
    client: TestClient, video: Path, tmp_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    trashed: list[Path] = []
    monkeypatch.setattr(jobs_mod, "send2trash", lambda p: trashed.append(Path(p)))
    job_id = _done(tmp_paths, video)
    r = _post(client, f"/jobs/{job_id}/delete")
    assert r.headers["HX-Redirect"] == "/history?deleted=1"
    assert len(trashed) == 1 and video.is_file()
    assert "Đã chuyển kết quả vào Thùng rác" in client.get("/history?deleted=1").text


def test_open_folder_uses_job_dir(
    client: TestClient, video: Path, tmp_paths: AppPaths, opened: Opened
) -> None:
    job_id = _done(tmp_paths, video)
    assert _post(client, f"/jobs/{job_id}/open-folder").status_code == 204
    assert opened.paths == [tmp_paths.jobs_dir / job_id]


def test_unknown_job_is_404(client: TestClient) -> None:
    assert client.get("/jobs/does-not-exist").status_code == 404


def test_sidebar_running_card(client: TestClient, video: Path, tmp_paths: AppPaths) -> None:
    assert client.get("/sidebar/running").text.strip() == ""
    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    s.heartbeat(job.id, 0.42, "classify")
    s.close()
    card = client.get("/sidebar/running").text
    assert "42%" in card and f"/jobs/{job.id}" in card


def test_sidebar_state_is_saved(client: TestClient, ctx: WebContext) -> None:
    _post(client, "/ui/sidebar", "collapsed=1")
    assert load_settings(ctx.paths.settings_file).settings.ui.sidebar_collapsed
    assert 'class="side collapsed"' in client.get("/").text


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows file names cannot contain < > (so no such video)"
)
def test_video_names_are_escaped(client: TestClient, tmp_path: Path, tmp_paths: AppPaths) -> None:
    evil = tmp_path / "<img src=x onerror=alert(1)>.mp4"
    evil.write_bytes(b"x" * 100)
    _done(tmp_paths, evil)
    page = client.get("/history").text
    assert "<img src=x" not in page and "&lt;img src=x onerror=alert(1)&gt;" in page


def test_video_names_with_html_characters_are_escaped(
    client: TestClient, tmp_path: Path, tmp_paths: AppPaths
) -> None:
    """The Windows-valid part of the check above: & and ' are legal in file names everywhere."""
    odd = tmp_path / "Tom & Jerry's 'cut'.mp4"
    odd.write_bytes(b"x" * 100)
    _done(tmp_paths, odd)
    page = client.get("/history").text
    assert "Tom &amp; Jerry&#39;s &#39;cut&#39;" in page


def test_quoted_or_escaped_paths_are_accepted() -> None:
    import sys

    from rea_desktop.web.pages import clean_pasted_path

    assert clean_pasted_path('  "C:\\Users\\Nhu\\Video mới.mp4" ') == "C:\\Users\\Nhu\\Video mới.mp4"
    if sys.platform != "win32":
        assert clean_pasted_path("/Users/a/My\\ Video.mp4") == "/Users/a/My Video.mp4"


def test_remote_images_in_markdown_are_not_loaded() -> None:
    from rea_desktop.web.pages import MD

    html = MD.render("![tracker](https://example.com/x.png) [site](https://example.com)")
    assert "<img" not in html and "tracker" in html and 'href="https://example.com"' in html


def test_missing_job_page_is_friendly_and_polling_stops(client: TestClient) -> None:
    page = client.get("/jobs/does-not-exist")
    assert page.status_code == 404 and "Về Lịch sử" in page.text
    assert client.get("/jobs/does-not-exist/progress", headers={"HX-Request": "true"}).status_code == 286
