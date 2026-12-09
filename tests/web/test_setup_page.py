from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from rea_desktop.core.paths import AppPaths
from rea_desktop.core.setup import ModelSetup
from rea_desktop.web.app import TOKEN_COOKIE, create_app
from rea_desktop.web.context import WebContext
from tests.fake_models import Gate, items
from tests.web.conftest import HX, TOKEN

FORM = {**HX, "Content-Type": "application/x-www-form-urlencoded"}


def _client(paths: AppPaths, setup: ModelSetup) -> TestClient:
    ctx = WebContext(paths=paths, open_folder=lambda p: None, vlm_configured=lambda: False, setup=setup)
    c = TestClient(create_app(TOKEN, ctx), base_url="http://127.0.0.1")
    c.cookies.set(TOKEN_COOKIE, TOKEN)
    return c


def _setup(paths: AppPaths, **kw: Any) -> ModelSetup:
    return ModelSetup(paths, items_factory=items(**kw), ffmpeg_check=lambda: Path("/usr/bin"))


def test_home_redirects_to_setup_and_analysis_is_blocked(tmp_paths: AppPaths, video: Path) -> None:
    gate = Gate()
    setup = _setup(tmp_paths, gate=gate)
    c = _client(tmp_paths, setup)
    r: Any = c.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/setup?first=1"
    page = c.get("/setup?first=1").text  # opening the screen starts the downloads
    assert "/setup/status?auto=1" in page
    # opened from Settings: the screen must not jump back to Analyze on its own
    assert "/setup/status?auto=0" in c.get("/setup").text
    assert "Chuẩn bị lần đầu" in page and "Tách giọng và nhạc" in page and "(tuỳ chọn)" in page
    assert setup.running
    # hide: the app is usable, but analysis waits for the models
    c.post("/setup/dismiss", headers=FORM)
    home = c.get("/").text
    assert "Nút Phân tích sẽ mở khi tải xong" in home and 'type="submit" disabled' in home
    refused = c.post("/jobs", content=f"path={video}&prompt_mode=none", headers=FORM)
    assert "đang tải dữ liệu phân tích" in refused.text
    assert "Đang tải dữ liệu phân tích" in c.get("/sidebar/running").text
    gate.release.set()
    setup.wait(10)
    assert "disabled" not in c.get("/").text.split('type="submit"')[1][:20]


def test_status_partial_and_auto_redirect_when_ready(tmp_paths: AppPaths) -> None:
    setup = _setup(tmp_paths, fail_optional=True)
    c = _client(tmp_paths, setup)
    setup.start()
    setup.wait(10)
    part = c.get("/setup/status", headers=HX).text
    assert "✓ Sẵn sàng" in part and "⚠ Bỏ qua" in part and "ai đang nói" in part
    stay: Any = c.get("/setup/status?auto=1", headers=HX)
    assert "HX-Redirect" not in stay.headers and "Bắt đầu dùng" in stay.text  # a warning to read first
    clean = _setup(tmp_paths, fail_optional=False)
    c2 = _client(tmp_paths, clean)
    clean.start()
    clean.wait(10)
    done: Any = c2.get("/setup/status?auto=1", headers=HX)
    assert done.headers.get("HX-Redirect") == "/"


def test_retry_button_after_required_failure(tmp_paths: AppPaths) -> None:
    setup = _setup(tmp_paths, fail_required=True)
    c = _client(tmp_paths, setup)
    setup.start()
    setup.wait(10)
    part = c.get("/setup/status", headers=HX).text
    assert "✗ Lỗi" in part and "Thử lại mục lỗi" in part and "kết nối mạng" in part
    setup.items_factory = items()
    setup._items = list(setup.items_factory())
    r: Any = c.post("/setup/retry", headers=FORM)
    assert r.headers["HX-Redirect"] == "/setup"
    setup.wait(10)
    assert setup.snapshot().ready


def test_no_setup_screen_when_models_present(tmp_paths: AppPaths) -> None:
    first = _setup(tmp_paths, fail_optional=False)
    first.start()
    first.wait(10)
    c = _client(tmp_paths, _setup(tmp_paths))  # a later launch
    assert c.get("/", follow_redirects=False).status_code == 200
