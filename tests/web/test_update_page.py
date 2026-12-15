"""Update screen, sidebar notice and update settings (web layer over core/update.py)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from rea_desktop.core import update as upd
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.settings import load_settings
from rea_desktop.core.update import Updater
from rea_desktop.web.app import TOKEN_COOKIE, create_app
from rea_desktop.web.context import WebContext
from tests.unit.test_update import FakeGitHub, pub_hex, release
from tests.web.conftest import HX, TOKEN


@pytest.fixture
def gh() -> tuple[FakeGitHub, Ed25519PrivateKey]:
    key = Ed25519PrivateKey.generate()
    notes = release("v0.2.0-rc.2", pre=True)
    notes["body"] = "## New\n- faster\n\n<script>alert(1)</script>"
    return FakeGitHub(key, [notes]), key


@pytest.fixture
def setup(
    tmp_paths: AppPaths, gh: tuple[FakeGitHub, Ed25519PrivateKey]
) -> tuple[TestClient, Updater, list[str]]:
    fake, key = gh
    quits: list[str] = []
    ctx = WebContext(paths=tmp_paths, open_folder=lambda p: None, vlm_configured=lambda: False)
    updater = Updater(
        tmp_paths,
        ctx.settings,
        fetch=fake.fetch,
        download_file=fake.download,
        public_key_hex=pub_hex(key),
        current="0.2.0rc1",
        platform="darwin",
    )
    ctx.updater = updater
    ctx.quit_app = lambda: quits.append("quit")
    s = load_settings(tmp_paths.settings_file).settings
    s.updates.prerelease = True
    tmp_paths.settings_file.write_text(s.model_dump_json(), encoding="utf-8")
    c = TestClient(create_app(TOKEN, ctx), base_url="http://127.0.0.1")
    c.cookies.set(TOKEN_COOKIE, TOKEN)
    return c, updater, quits


def _post(c: TestClient, url: str, body: str = "") -> Any:
    return c.post(url, content=body, headers={**HX, "Content-Type": "application/x-www-form-urlencoded"})


def test_no_update_yet_offers_a_check(setup: tuple[TestClient, Updater, list[str]]) -> None:
    c, _, _ = setup
    r = c.get("/update")
    assert r.status_code == 200 and "Kiểm tra ngay" in r.text and "Cập nhật</h1>" in r.text
    assert c.get("/sidebar/running").text.count("/update") == 0


def test_check_shows_the_new_version_with_safe_notes(setup: tuple[TestClient, Updater, list[str]]) -> None:
    c, _, _ = setup
    r = _post(c, "/update/check")
    assert "Đã có bản 0.2.0rc2" in r.text and "bản thử" in r.text
    assert "<h2>New</h2>" in r.text and "<script>" not in r.text  # markdown on, raw HTML off
    assert 'href="/update"' in c.get("/sidebar/running").text


def test_download_then_install_closes_the_window(
    setup: tuple[TestClient, Updater, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, updater, quits = setup
    updater.check()
    updater.download()  # the button starts it on a thread; here it runs inline
    r = c.get("/update/status")
    assert r.status_code == 286 and "Khởi động lại và cập nhật" in r.text
    # from source: the install button explains instead
    assert "git pull" in r.text
    r = _post(c, "/update/install")
    assert "git pull" in r.text and not quits

    launched: list[bool] = []
    monkeypatch.setattr(upd, "frozen", lambda: True)
    monkeypatch.setattr(upd, "other_app_processes", lambda: [])
    monkeypatch.setattr(upd, "mac_can_replace", lambda: True)
    monkeypatch.setattr(upd, "launch_installer", lambda path, work, relaunch: launched.append(relaunch))
    r = _post(c, "/update/install")
    assert launched == [True] and "app đóng lại ngay" in r.text


def test_install_waits_for_a_running_analysis(
    setup: tuple[TestClient, Updater, list[str]], monkeypatch: pytest.MonkeyPatch, tmp_paths: AppPaths
) -> None:
    from rea_desktop.core.jobs import JobStore

    c, updater, _ = setup
    updater.check()
    updater.download()
    monkeypatch.setattr(upd, "frozen", lambda: True)
    monkeypatch.setattr(upd, "other_app_processes", lambda: [])
    monkeypatch.setattr(upd, "launch_installer", lambda *a: pytest.fail("must wait"))
    video = tmp_paths.data.parent / "a.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"x")
    s = JobStore(tmp_paths)
    s.create(video)
    s.close()
    r = _post(c, "/update/install")
    assert "Đang có video được phân tích" in r.text


def test_mac_without_write_access_opens_the_disk_image(
    setup: tuple[TestClient, Updater, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, updater, quits = setup
    updater.check()
    updater.download()
    opened: list[list[str]] = []
    monkeypatch.setattr(upd, "frozen", lambda: True)
    monkeypatch.setattr(upd, "IS_WINDOWS", False)
    monkeypatch.setattr(upd, "other_app_processes", lambda: [])
    monkeypatch.setattr(upd, "mac_can_replace", lambda: False)
    monkeypatch.setattr(upd.subprocess, "Popen", lambda cmd, **kw: opened.append(cmd))
    r = _post(c, "/update/install")
    assert opened and opened[0][0] == "open" and "kéo app mới vào Applications" in r.text and not quits


def test_update_settings_are_saved(setup: tuple[TestClient, Updater, list[str]], tmp_paths: AppPaths) -> None:
    c, _, _ = setup
    assert 'id="updates"' in c.get("/settings").text
    _post(c, "/settings/updates", "check=1&auto=1")
    saved = json.loads(tmp_paths.settings_file.read_text(encoding="utf-8"))["updates"]
    assert saved == {"check": True, "auto": True, "prerelease": False}


def test_saving_update_settings_checks_again_at_once(
    setup: tuple[TestClient, Updater, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, updater, _ = setup
    threads: list[Any] = []
    real = updater.check_soon
    monkeypatch.setattr(updater, "check_soon", lambda: threads.append(real()) or threads[-1])
    _post(c, "/settings/updates", "check=1")  # test versions off: rc.2 is not offered
    threads[-1].join(timeout=5)
    assert updater.snapshot().status == "current"
    _post(c, "/settings/updates", "check=1&prerelease=1")
    assert len(threads) == 2
    threads[-1].join(timeout=5)
    assert updater.snapshot().status == "available" and updater.snapshot().release is not None
    _post(c, "/settings/updates", "")  # checks turned off: no network call
    assert len(threads) == 2


def test_update_screen_without_an_updater(client: TestClient) -> None:
    r = client.get("/update")
    assert r.status_code == 200 and "Chỉ cửa sổ app mới kiểm tra cập nhật" in r.text
