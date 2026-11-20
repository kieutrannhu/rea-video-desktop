from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from rea_desktop.core import vlm
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.settings import load_settings
from rea_desktop.web.app import TOKEN_COOKIE, create_app
from rea_desktop.web.context import WebContext
from tests.fake_vlm import fake_vlm
from tests.web.conftest import HX, TOKEN

FORM = {**HX, "Content-Type": "application/x-www-form-urlencoded"}


def _client(tmp_paths: AppPaths, opened: list[Path] | None = None) -> TestClient:
    # vlm_configured left as None: the real Settings + (in-memory) keychain decide
    ctx = WebContext(paths=tmp_paths, open_folder=(opened.append if opened is not None else lambda p: None))
    c = TestClient(create_app(TOKEN, ctx), base_url="http://127.0.0.1")
    c.cookies.set(TOKEN_COOKIE, TOKEN)
    return c


def test_settings_page_renders_all_sections(tmp_paths: AppPaths) -> None:
    page = _client(tmp_paths).get("/settings").text
    for text in (
        "VLM (tuỳ chọn)",
        "Đang tắt",
        "tính phí theo lượt",
        "Số video phân tích cùng lúc",
        "Dựng lại lịch sử",
        "Giới thiệu",
        "Giấy phép bên thứ ba",
        "Apache-2.0",
        "GPL",
    ):
        assert text in page, text


def test_enable_without_fields_or_key_is_refused(tmp_paths: AppPaths) -> None:
    c = _client(tmp_paths)
    r = c.post("/settings/vlm", content="enabled=1&base_url=&model=", headers=FORM)
    assert "Cần nhập cả địa chỉ dịch vụ và tên model" in r.text
    r = c.post("/settings/vlm", content="enabled=1&base_url=https://api.x.com/v1&model=m", headers=FORM)
    assert "Cần nhập API key" in r.text
    r = c.post(
        "/settings/vlm", content="enabled=1&base_url=http://api.x.com/v1&model=m&api_key=k", headers=FORM
    )
    assert "https://" in r.text
    assert not load_settings(tmp_paths.settings_file).settings.vlm.enabled


def test_save_vlm_keeps_key_out_of_files_and_page(tmp_paths: AppPaths) -> None:
    c = _client(tmp_paths)
    assert 'value="vlm" disabled' in c.get("/").text
    r: Any = c.post(
        "/settings/vlm",
        content="enabled=1&base_url=https://api.x.com/v1/&model=vision-1&media=frames&api_key=sk-very-secret",
        headers=FORM,
    )
    assert r.headers["HX-Redirect"] == "/settings?msg=vlm_saved"
    s = load_settings(tmp_paths.settings_file).settings
    assert (s.vlm.enabled, s.vlm.base_url, s.vlm.model, s.vlm.media) == (
        True,
        "https://api.x.com/v1",
        "vision-1",
        "frames",
    )
    assert vlm.get_api_key() == "sk-very-secret"
    assert "sk-very-secret" not in tmp_paths.settings_file.read_text(encoding="utf-8")
    page = c.get("/settings?msg=vlm_saved").text
    assert "sk-very-secret" not in page and "Đã lưu cài đặt VLM" in page and "Đang bật" in page
    assert 'value="vlm" disabled' not in c.get("/").text  # the analyze page now offers the VLM

    # saving again with an empty key field keeps the stored key
    c.post(
        "/settings/vlm",
        content="enabled=1&base_url=https://api.x.com/v1&model=vision-2&api_key=",
        headers=FORM,
    )
    assert vlm.get_api_key() == "sk-very-secret"


def test_delete_key_turns_vlm_off(tmp_paths: AppPaths) -> None:
    c = _client(tmp_paths)
    c.post("/settings/vlm", content="enabled=1&base_url=https://a.com/v1&model=m&api_key=k", headers=FORM)
    r: Any = c.post("/settings/vlm/delete-key", headers=FORM)
    assert r.headers["HX-Redirect"] == "/settings?msg=key_deleted"
    assert vlm.get_api_key() is None and not load_settings(tmp_paths.settings_file).settings.vlm.enabled


def test_test_connection_uses_form_values_or_stored_key(tmp_paths: AppPaths) -> None:
    c = _client(tmp_paths)
    with fake_vlm() as fv:
        ok = c.post(
            "/settings/vlm/test",
            content=f"base_url={fv.base_url}&model=v&api_key={fv.good_key}",
            headers=FORM,
        )
        assert "Kết nối được tới 127.0.0.1" in ok.text
        bad = c.post(
            "/settings/vlm/test", content=f"base_url={fv.base_url}&model=v&api_key=nope", headers=FORM
        )
        assert "từ chối API key" in bad.text
        vlm.set_api_key(fv.good_key)
        stored = c.post(
            "/settings/vlm/test", content=f"base_url={fv.base_url}&model=v&api_key=", headers=FORM
        )
        assert "Kết nối được" in stored.text


def test_general_rebuild_and_open_data(tmp_paths: AppPaths, video: Path) -> None:
    opened: list[Path] = []
    c = _client(tmp_paths, opened)
    c.post("/settings/general", content="max_concurrent_jobs=2", headers=FORM)
    assert load_settings(tmp_paths.settings_file).settings.max_concurrent_jobs == 2
    c.post("/settings/general", content="max_concurrent_jobs=9", headers=FORM)  # ignored, not crashing
    assert load_settings(tmp_paths.settings_file).settings.max_concurrent_jobs == 2

    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    s.finish_done(job.id, AnalysisSummary(shot_count=1, made_summary={}, vlm_used=False))
    s.conn.execute("DELETE FROM jobs")
    s.close()
    r: Any = c.post("/settings/rebuild-history", headers=FORM)
    assert r.headers["HX-Redirect"] == "/settings?msg=rebuilt_1"
    assert "Đã dựng lại lịch sử: 1 video" in c.get("/settings?msg=rebuilt_1").text
    assert "Video quảng cáo nước ép.mp4" in c.get("/history").text

    c.post("/settings/open-data", headers=FORM)
    assert opened == [tmp_paths.data]
