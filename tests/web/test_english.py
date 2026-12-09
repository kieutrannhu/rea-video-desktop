"""English UI: same strings as Vietnamese, the app's default, and no Vietnamese left on English pages."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rea_desktop.core.errors import VideoNotFoundError
from rea_desktop.core.i18n import I18N_DIR, LANGS, local_time, using_lang
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.settings import Settings
from rea_desktop.web.app import TOKEN_COOKIE, create_app
from rea_desktop.web.context import WebContext
from tests.web.conftest import HX, TOKEN
from tests.web.test_result import make_output

VIETNAMESE = re.compile(
    "[ăâđêôơưạảãàáầấậẩẫằắặẳẵèéẹẻẽềếệểễìíịỉĩòóọỏõồốộổỗờớợởỡùúụủũừứựửữỳýỵỷỹ]", re.IGNORECASE
)
PLACEHOLDER = re.compile(r"\{(\w+)\}")
# Allowed: text from the test "video" itself (speech, subtitles: data, not UI), and the language picker,
# which names Vietnamese in Vietnamese so a Vietnamese speaker can always find it.
VIDEO_DATA = ("Ép một ly", "xin chào", "Tiếng Việt", "Ngôn ngữ")


def _load(lang: str) -> dict[str, str]:
    return json.loads((I18N_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def test_every_language_has_the_same_strings_and_placeholders() -> None:
    files = {lang: _load(lang) for lang in LANGS}
    keys = set(files["en"])
    for lang, data in files.items():
        assert set(data) == keys, f"{lang}.json: missing {keys - set(data)}, extra {set(data) - keys}"
        for k in keys:
            assert set(PLACEHOLDER.findall(data[k])) == set(PLACEHOLDER.findall(files["en"][k])), (lang, k)


def test_english_strings_have_no_vietnamese_left() -> None:
    left = {k: v for k, v in _load("en").items() if VIETNAMESE.search(v) and k != "general_language"}
    assert left == {}


def test_english_is_the_default() -> None:
    assert Settings().ui_language == "en"


def test_core_errors_follow_the_language() -> None:
    with using_lang("en"), pytest.raises(VideoNotFoundError, match="Video file not found"):
        JobStore.__new__(JobStore).create(Path("/no/such/clip.mp4"))
    with using_lang("vi"), pytest.raises(VideoNotFoundError, match="Không tìm thấy file video"):
        JobStore.__new__(JobStore).create(Path("/no/such/clip.mp4"))


def test_dates_do_not_mix_up_day_and_month() -> None:
    iso = "2026-12-09T12:00:00+00:00"
    assert re.fullmatch(r"2026-12-\d\d \d\d:\d\d", local_time(iso, "en"))
    assert re.fullmatch(r"\d\d/12/2026 \d\d:\d\d", local_time(iso, "vi"))


@pytest.fixture
def en_paths(tmp_path: Path) -> AppPaths:
    root = tmp_path / "data-en"
    return AppPaths(data=root / "data", cache=root / "cache", config=root / "config", logs=root / "logs")


@pytest.fixture
def en_client(en_paths: AppPaths) -> Iterator[TestClient]:
    ctx = WebContext(
        paths=en_paths,
        open_folder=lambda p: None,
        vlm_configured=lambda: False,
        claude_config=lambda: en_paths.data / "claude.json",
        claude_cli=lambda: None,
        claude_code_config=lambda: en_paths.data / "cc.json",
        codex_config=lambda: en_paths.data / "codex" / "config.toml",
    )
    c = TestClient(create_app(TOKEN, ctx), base_url="http://127.0.0.1")
    c.cookies.set(TOKEN_COOKIE, TOKEN)
    yield c


@pytest.fixture
def en_done_job(en_paths: AppPaths, tmp_path: Path) -> str:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 1000)
    s = JobStore(en_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    make_output(s.job_dir(job.id), with_prompt=False)
    s.finish_done(
        job.id,
        AnalysisSummary(shot_count=2, made_summary={"live_action": 0.5, "ai_video": 0.5}, vlm_used=False),
    )
    s.close()
    return job.id


def _ui_text(html: str) -> str:
    for data in VIDEO_DATA:
        html = html.replace(data, "")
    return html


def test_english_pages_have_no_vietnamese(en_client: TestClient, en_done_job: str) -> None:
    for path in ("/", "/history", "/connect", "/settings", "/setup", f"/jobs/{en_done_job}", "/jobs/nope"):
        html = en_client.get(path).text
        assert '<html lang="en">' in html, path
        found = VIETNAMESE.findall(_ui_text(html))
        assert not found, f"{path}: Vietnamese left in the English UI: {found[:10]}"


def test_switching_language_in_settings(en_client: TestClient) -> None:
    assert "Settings" in en_client.get("/settings").text
    r = en_client.post("/settings/general", content="max_concurrent_jobs=1&ui_language=vi", headers=HX)
    assert r.headers["HX-Redirect"] == "/settings?msg=general_saved"
    page = en_client.get("/settings?msg=general_saved").text
    assert '<html lang="vi">' in page and "Cài đặt" in page and "Đã lưu." in page
    en_client.post("/settings/general", content="ui_language=xx", headers=HX)  # unknown value: ignored
    assert '<html lang="vi">' in en_client.get("/settings").text


def test_saved_job_errors_show_in_the_current_language() -> None:
    from rea_desktop.core.i18n import job_error_text

    saved_in_vietnamese = "Việc phân tích bị dừng giữa chừng (app bị tắt hoặc máy tắt). Hãy chạy lại."
    assert job_error_text("worker_lost", saved_in_vietnamese, "en").startswith("The analysis stopped halfway")
    assert job_error_text("some_new_code", "kept as saved", "en") == "kept as saved"
    assert job_error_text(None, None, "en") == "?"
