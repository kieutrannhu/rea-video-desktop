from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from rea_desktop.core.connect import SERVER_NAME, touch_last_seen
from rea_desktop.core.paths import AppPaths
from rea_desktop.web.app import TOKEN_COOKIE, create_app
from rea_desktop.web.context import WebContext
from tests.web.conftest import HX, TOKEN


def _client(tmp_paths: AppPaths, cfg: Path, cli: Path | None = None) -> TestClient:
    ctx = WebContext(
        paths=tmp_paths,
        open_folder=lambda p: None,
        vlm_configured=lambda: False,
        claude_config=lambda: cfg,
        claude_cli=lambda: cli,
        claude_code_config=lambda: cfg.parent / "claude-code.json",
        codex_config=lambda: cfg.parent / "codex" / "config.toml",
    )
    c = TestClient(create_app(TOKEN, ctx), base_url="http://127.0.0.1")
    c.cookies.set(TOKEN_COOKIE, TOKEN)
    return c


def test_connect_page_shows_all_three_apps(tmp_paths: AppPaths, tmp_path: Path) -> None:
    page = _client(tmp_paths, tmp_path / "Claude" / "claude_desktop_config.json").get("/connect").text
    assert "Claude Desktop" in page and "Claude Code" in page and "Codex / ChatGPT desktop" in page
    assert "claude mcp add rea-desktop" in page and "[mcp_servers.rea-desktop]" in page
    assert "Chưa thấy Claude Desktop" in page  # folder does not exist in this test
    assert "Chưa thấy Claude Code" in page and "Chưa thấy Codex" in page
    assert "Chưa có ứng dụng AI nào kết nối" in page


def test_add_to_claude_desktop_from_the_page(tmp_paths: AppPaths, tmp_path: Path) -> None:
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}), encoding="utf-8")
    c = _client(tmp_paths, cfg)
    assert 'hx-post="/connect/claude-desktop"' in c.get("/connect").text
    r: Any = c.post("/connect/claude-desktop", headers=HX)
    assert r.headers["HX-Redirect"] == "/connect?done=desktop"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert set(data["mcpServers"]) == {"other", SERVER_NAME}
    page = c.get("/connect?done=desktop").text
    assert (
        "Đã kết nối rea-desktop với Claude Desktop" in page
        and 'hx-post="/connect/claude-desktop"' not in page
    )


def test_broken_claude_config_shows_message(tmp_paths: AppPaths, tmp_path: Path) -> None:
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir()
    cfg.write_text("{broken", encoding="utf-8")
    r = _client(tmp_paths, cfg).post("/connect/claude-desktop", headers=HX)
    assert "đang có lỗi định dạng" in r.text and cfg.read_text(encoding="utf-8") == "{broken"


def test_last_seen_is_shown(tmp_paths: AppPaths, tmp_path: Path) -> None:
    touch_last_seen(tmp_paths.data)
    assert (
        "Lần cuối một ứng dụng AI dùng rea-desktop"
        in _client(tmp_paths, tmp_path / "c.json").get("/connect").text
    )


def test_unknown_done_value_does_not_break_the_page(tmp_paths: AppPaths, tmp_path: Path) -> None:
    assert _client(tmp_paths, tmp_path / "c.json").get("/connect?done=<x>").status_code == 200


def test_connect_codex_from_the_page(tmp_paths: AppPaths, tmp_path: Path) -> None:
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    codex = cfg.parent / "codex" / "config.toml"
    codex.parent.mkdir(parents=True)
    c = _client(tmp_paths, cfg)
    assert 'hx-post="/connect/codex"' in c.get("/connect").text
    r: Any = c.post("/connect/codex", headers=HX)
    assert r.headers["HX-Redirect"] == "/connect?done=codex"
    assert "[mcp_servers.rea-desktop]" in codex.read_text(encoding="utf-8")
    assert 'hx-post="/connect/codex"' not in c.get("/connect").text


def test_connect_claude_code_from_the_page(
    tmp_paths: AppPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    from rea_desktop.core import connect

    seen: list[list[str]] = []
    monkeypatch.setattr(
        connect, "_run", lambda argv: seen.append(argv) or subprocess.CompletedProcess(argv, 0, "", "")
    )
    c = _client(tmp_paths, tmp_path / "Claude" / "c.json", cli=tmp_path / "claude")
    assert 'hx-post="/connect/claude-code"' in c.get("/connect").text
    r: Any = c.post("/connect/claude-code", headers=HX)
    assert r.headers["HX-Redirect"] == "/connect?done=code"
    assert [a[2] for a in seen] == ["remove", "add"]


def test_connect_claude_code_without_cli(tmp_paths: AppPaths, tmp_path: Path) -> None:
    r = _client(tmp_paths, tmp_path / "c.json").post("/connect/claude-code", headers=HX)
    assert "Chưa thấy Claude Code" in r.text
