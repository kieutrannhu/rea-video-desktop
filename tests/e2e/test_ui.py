"""Browser tests of the window's pages with Playwright (installed Chrome, else Playwright's Chromium).

The real web server runs in-process with a real worker thread; analysis children are the fake ones from
tests/unit/test_worker.py, so a "video" finishes in a second. Run: uv run pytest -m e2e
"""

from __future__ import annotations

import contextlib
import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

from rea_desktop.core import jobs as jobs_mod
from rea_desktop.core.errors import ReaDesktopError
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.worker import Worker
from rea_desktop.desktop import start_server
from rea_desktop.web.context import WebContext
from tests.unit.test_worker import child_hangs_with_grandchild, child_ok
from tests.web.test_result import make_output

pytestmark = pytest.mark.e2e
TOKEN = "e2e-token"


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome")
        except Exception:
            b = p.chromium.launch()
        yield b
        b.close()


@dataclass
class App:
    base: str
    paths: AppPaths
    claude_config: Path
    opened: list[Path]


def _start(tmp_paths: AppPaths, tmp_path: Path, child: object) -> Iterator[App]:
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
    opened: list[Path] = []
    ctx = WebContext(
        paths=tmp_paths,
        open_folder=opened.append,
        vlm_configured=lambda: False,
        claude_config=lambda: cfg,
        # never the real Claude Code / Codex of this computer
        claude_cli=lambda: None,
        claude_code_config=lambda: tmp_path / "claude-code.json",
        codex_config=lambda: tmp_path / "codex" / "config.toml",
    )
    server, port = start_server(TOKEN, ctx)
    stop = threading.Event()
    worker = Worker(tmp_paths, poll_s=0.2, child_target=child)  # type: ignore[arg-type]
    t = threading.Thread(target=worker.run_forever, args=(stop,), daemon=True)
    t.start()
    yield App(f"http://127.0.0.1:{port}", tmp_paths, cfg, opened)
    stop.set()
    if worker.current_job_id:
        s = JobStore(tmp_paths)
        with contextlib.suppress(ReaDesktopError):  # it may finish between the check and the call
            s.request_cancel(worker.current_job_id)
        s.close()
    t.join(15)
    server.should_exit = True


@pytest.fixture
def app(tmp_paths: AppPaths, tmp_path: Path) -> Iterator[App]:
    yield from _start(tmp_paths, tmp_path, child_ok)


@pytest.fixture
def slow_app(tmp_paths: AppPaths, tmp_path: Path) -> Iterator[App]:
    yield from _start(tmp_paths, tmp_path, child_hangs_with_grandchild)


@pytest.fixture(params=["light", "dark"])
def page(browser: Browser, request: pytest.FixtureRequest) -> Iterator[Page]:
    ctx = browser.new_context(
        viewport={"width": 1200, "height": 800},
        color_scheme=request.param,
        permissions=["clipboard-read", "clipboard-write"],
    )
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and not _expected(m.text) else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    yield pg
    ctx.close()
    assert errors == [], errors  # no JavaScript errors on any page, in either theme


def _open(page: Page, app: App, path: str = "/") -> None:
    page.goto(f"{app.base}/?token={TOKEN}")
    if path != "/":
        page.goto(app.base + path)


def _done_job(app: App, video: Path, with_prompt: bool = True) -> str:
    s = JobStore(app.paths)
    job, _ = s.create(video, force=True)
    s.claim_next(pid=1, max_running=99, only_id=job.id)
    make_output(s.job_dir(job.id), with_prompt=with_prompt)
    s.finish_done(
        job.id,
        AnalysisSummary(shot_count=2, made_summary={"live_action": 0.5, "ai_video": 0.5}, vlm_used=False),
    )
    s.close()
    return job.id


def test_analyze_to_result_flow(page: Page, app: App, video: Path) -> None:
    _open(page, app)
    expect(page.get_by_role("heading", name="Phân tích video")).to_be_visible()
    page.get_by_label("Hoặc dán đường dẫn file video").fill(str(video))
    page.get_by_role("button", name="Phân tích", exact=True).click()
    # progress page, then the worker finishes and the page moves to the result on its own
    expect(page.get_by_text("1 cảnh")).to_be_visible(timeout=20_000)
    expect(page.get_by_role("tab", name="Các cảnh")).to_have_class("tab on")


def test_empty_submit_and_duplicate_dialog(page: Page, app: App, video: Path) -> None:
    _done_job(app, video)
    _open(page, app)
    page.get_by_role("button", name="Phân tích", exact=True).click()
    expect(page.get_by_role("alert")).to_contain_text("Chọn một video trước")
    page.get_by_label("Hoặc dán đường dẫn file video").fill(str(video))
    page.get_by_role("button", name="Phân tích", exact=True).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Video này đã được phân tích")
    dialog.get_by_role("link", name="Mở kết quả cũ").click()
    expect(page.get_by_role("tab", name="Các cảnh")).to_be_visible()


def test_result_tabs_filters_copy_and_report(page: Page, app: App, video: Path) -> None:
    job_id = _done_job(app, video)
    _open(page, app, f"/jobs/{job_id}")
    cards = page.locator("article.shot")
    expect(cards).to_have_count(2)
    page.get_by_role("button", name="⚠ Cần soát lại (1)").click()
    expect(cards.locator("visible=true")).to_have_count(1)
    page.get_by_role("button", name="Tất cả (2)").click()
    expect(cards.locator("visible=true")).to_have_count(2)

    page.get_by_role("button", name="Sao chép prompt").first.click()
    expect(page.locator("#toast")).to_have_text("Đã sao chép")
    assert page.evaluate("navigator.clipboard.readText()").startswith("Close-up shot 1")

    page.get_by_role("tab", name="Âm thanh và chữ").click()
    expect(page.locator("#t-audio")).to_be_visible()
    expect(page.locator("#t-audio audio")).to_have_count(1)
    expect(page.get_by_role("link", name="Lưu phụ đề SRT")).to_be_visible()

    page.get_by_role("tab", name="Kế hoạch làm lại").click()
    expect(page.locator("#t-remake .md table")).to_have_count(1)

    page.get_by_role("tab", name="Báo cáo đầy đủ").click()
    frame = page.frame_locator("iframe.report")
    expect(frame.locator("body")).to_contain_text("report")


def test_claude_command_shown_when_no_prompts(page: Page, app: App, video: Path) -> None:
    job_id = _done_job(app, video, with_prompt=False)
    _open(page, app, f"/jobs/{job_id}")
    page.get_by_role("button", name="Sao chép câu lệnh").click()
    assert f"(job {job_id})" in page.evaluate("navigator.clipboard.readText()")


def test_cancel_with_own_confirm_dialog(page: Page, slow_app: App, video: Path) -> None:
    _open(page, slow_app)
    page.get_by_label("Hoặc dán đường dẫn file video").fill(str(video))
    page.get_by_role("button", name="Phân tích", exact=True).click()
    expect(page.locator("main").get_by_text("Cắt cảnh")).to_be_visible()
    page.wait_for_timeout(2500)  # let the polled block refresh at least once
    page.get_by_role("button", name="Huỷ", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name="Đồng ý").click()
    expect(page.get_by_text("Đã huỷ phân tích video này.")).to_be_visible(timeout=15_000)


def test_history_search_and_delete(
    page: Page, app: App, video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trashed: list[Path] = []
    monkeypatch.setattr(jobs_mod, "send2trash", lambda p: trashed.append(Path(p)))
    _done_job(app, video)
    _open(page, app, "/history")
    rows = page.locator("#history-rows tbody tr")
    expect(rows).to_have_count(1)
    page.get_by_placeholder("Tìm theo tên video").fill("không-có")
    expect(page.get_by_text("Không có video nào khớp")).to_be_visible()
    page.get_by_placeholder("Tìm theo tên video").fill("nước ép")
    expect(rows).to_have_count(1)
    rows.first.get_by_role("button", name="Xoá").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Thùng rác")
    dialog.get_by_role("button", name="Thôi").click()
    expect(rows).to_have_count(1)
    rows.first.get_by_role("button", name="Xoá").click()
    page.get_by_role("dialog").get_by_role("button", name="Đồng ý").click()
    expect(page.get_by_text("Đã chuyển kết quả vào Thùng rác")).to_be_visible()
    assert len(trashed) == 1 and video.is_file()


def test_sidebar_collapse_persists(page: Page, app: App) -> None:
    _open(page, app)
    page.get_by_role("button", name="Thu nhỏ thanh bên").click()
    expect(page.locator("#side")).to_have_class("side collapsed")
    page.wait_for_timeout(300)
    page.reload()
    expect(page.locator("#side")).to_have_class("side collapsed")
    page.get_by_role("button", name="Mở rộng thanh bên").click()
    expect(page.locator("#side")).to_have_class("side")


def test_connect_page_adds_to_claude_desktop(page: Page, app: App) -> None:
    _open(page, app, "/connect")
    expect(page.get_by_text("Chưa thấy Claude Code")).to_be_visible()
    page.get_by_text("Tự làm bằng tay").first.click()  # the manual snippet is one click away
    expect(page.get_by_text('"mcpServers"')).to_be_visible()
    page.get_by_role("button", name="Kết nối").first.click()
    page.get_by_role("dialog").get_by_role("button", name="Đồng ý").click()
    expect(page.get_by_text("Đã kết nối rea-desktop với Claude Desktop")).to_be_visible()
    data = json.loads(app.claude_config.read_text(encoding="utf-8"))
    assert set(data["mcpServers"]) == {"other", "rea-desktop"}


def test_every_page_renders_cleanly(page: Page, app: App, video: Path) -> None:
    job_id = _done_job(app, video)
    for path in ("/", "/history", "/connect", "/settings", "/update", f"/jobs/{job_id}"):
        _open(page, app, path)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path
        text = page.locator("body").inner_text()
        # template slips: a dict method or a missing string key showing up as text
        for bad in ("built-in method", "<bound method", "{{", "}}", "None"):
            assert bad not in text, (path, bad)
        overflowing = page.evaluate(
            "[...document.querySelectorAll('.card, .shot')].filter(e => e.scrollWidth > e.clientWidth + 1).length"
        )
        assert overflowing == 0, path


def _expected(text: str) -> bool:
    # The core's report.html may contain scripts; the sandboxed frame refusing them is the point.
    return "frame is sandboxed and the 'allow-scripts' permission is not set" in text


def test_settings_vlm_flow(page: Page, tmp_paths: AppPaths) -> None:
    from rea_desktop.core import vlm
    from tests.fake_vlm import fake_vlm

    # real Settings + (in-memory) keychain decide whether the VLM is ready
    server, port = start_server(TOKEN, WebContext(paths=tmp_paths, open_folder=lambda p: None))
    base = f"http://127.0.0.1:{port}"
    try:
        with fake_vlm() as fv:
            page.goto(f"{base}/?token={TOKEN}")
            expect(page.get_by_role("radio", name="Bằng VLM trong app")).to_be_disabled()
            page.goto(f"{base}/settings")
            expect(page.get_by_text("Đang tắt")).to_be_visible()
            page.get_by_label("Bật VLM").check()
            page.get_by_label("Địa chỉ dịch vụ").fill(fv.base_url)
            page.get_by_label("Tên model").fill("vision-1")
            page.get_by_label("API key").fill(fv.good_key)
            fv.mode = "slow"  # the user must see that something is happening
            indicator = page.locator("#vlm-testing")
            expect(indicator).to_be_hidden()
            page.get_by_role("button", name="Kiểm tra kết nối").click()
            expect(indicator).to_be_visible()
            expect(page.get_by_role("button", name="Kiểm tra kết nối")).to_be_disabled()
            expect(page.get_by_role("alert")).to_contain_text("Kết nối được tới 127.0.0.1")
            expect(indicator).to_be_hidden()
            fv.mode = "ok"
            page.get_by_role("button", name="Lưu", exact=True).first.click()
            expect(page.get_by_text("Đã lưu cài đặt VLM.")).to_be_visible()
            expect(page.get_by_text("Đang bật")).to_be_visible()
            assert page.get_by_label("API key").input_value() == ""  # the stored key never comes back
            assert fv.good_key not in page.content()
            assert vlm.get_api_key() == fv.good_key
            page.goto(f"{base}/")
            expect(page.get_by_role("radio", name="Bằng VLM trong app")).to_be_enabled()
    finally:
        server.should_exit = True


def test_first_run_setup_flow(page: Page, tmp_paths: AppPaths) -> None:
    from rea_desktop.core.setup import ModelSetup
    from tests.fake_models import Gate, items

    gate = Gate()
    setup = ModelSetup(tmp_paths, items_factory=items(gate=gate), ffmpeg_check=lambda: Path("/usr/bin"))
    server, port = start_server(
        TOKEN,
        WebContext(paths=tmp_paths, open_folder=lambda p: None, vlm_configured=lambda: False, setup=setup),
    )
    base = f"http://127.0.0.1:{port}"
    try:
        page.goto(f"{base}/?token={TOKEN}")  # first launch lands on the setup screen
        expect(page.get_by_role("heading", name="Chuẩn bị lần đầu")).to_be_visible()
        expect(page.get_by_text("Đang tải", exact=False).first).to_be_visible()
        expect(page.get_by_text("⚠ Bỏ qua")).to_have_count(0)
        page.get_by_role("button", name="Ẩn xuống, tải ngầm").click()
        expect(page.get_by_role("heading", name="Phân tích video")).to_be_visible()
        expect(page.get_by_role("button", name="Phân tích", exact=True)).to_be_disabled()
        expect(page.locator("#side").get_by_text("Đang tải dữ liệu phân tích")).to_be_visible()
        gate.release.set()
        setup.wait(15)
        page.goto(f"{base}/setup")
        expect(page.get_by_text("Đã sẵn sàng. Bạn có thể phân tích video.")).to_be_visible()
        expect(page.get_by_text("⚠ Bỏ qua")).to_be_visible()  # optional speaker model failed: warning only
        page.get_by_role("link", name="Bắt đầu dùng").click()
        expect(page.get_by_role("button", name="Phân tích", exact=True)).to_be_enabled()
    finally:
        server.should_exit = True


def test_update_flow(page: Page, tmp_paths: AppPaths) -> None:
    """Check, see the new version in the sidebar, download with progress, get the install button."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from rea_desktop.core.update import Updater
    from tests.unit.test_update import FakeGitHub, pub_hex, release

    key = Ed25519PrivateKey.generate()
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    tmp_paths.settings_file.write_text(
        '{"ui_language": "vi", "updates": {"prerelease": true}}', encoding="utf-8"
    )
    ctx = WebContext(paths=tmp_paths, open_folder=lambda p: None, vlm_configured=lambda: False)
    ctx.updater = Updater(
        tmp_paths,
        ctx.settings,
        fetch=gh.fetch,
        download_file=gh.download,
        public_key_hex=pub_hex(key),
        current="0.2.0rc1",
        platform="darwin",
    )
    server, port = start_server(TOKEN, ctx)
    try:
        page.goto(f"http://127.0.0.1:{port}/update?token={TOKEN}")
        page.get_by_role("button", name="Kiểm tra ngay").click()
        expect(page.get_by_text("Đã có bản 0.2.0rc2")).to_be_visible()
        expect(page.locator(".running.update")).to_be_visible(timeout=5000)
        page.get_by_role("button", name="Cập nhật (0 MB)").click()
        expect(page.get_by_role("button", name="Khởi động lại và cập nhật")).to_be_visible(timeout=5000)
        expect(page.get_by_text("git pull")).to_be_visible()  # running from source: explained, not installed
    finally:
        server.should_exit = True
