from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from rea_desktop.core import connect
from rea_desktop.core.connect import (
    SERVER_NAME,
    ClaudeConfigError,
    add_to_claude_desktop,
    claude_code_command,
    claude_desktop_snippet,
    claude_desktop_status,
    codex_snippet,
    last_seen,
    mcp_command,
    server_entry,
    touch_last_seen,
)


def test_command_points_at_this_install() -> None:
    command, args = mcp_command()
    assert Path(command).is_file() and args[-1] == "mcp"


def test_snippets_are_valid_and_match() -> None:
    entry = server_entry()
    assert json.loads(claude_desktop_snippet())["mcpServers"][SERVER_NAME] == entry
    toml = tomllib.loads(codex_snippet())
    assert toml["mcp_servers"][SERVER_NAME] == entry
    assert claude_code_command().startswith("claude mcp add rea-desktop --scope user -- ")


def test_codex_snippet_keeps_windows_backslashes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(connect, "mcp_command", lambda: (r"C:\Program Files\rea\rea-desktop.exe", ["mcp"]))
    parsed = tomllib.loads(codex_snippet())
    assert parsed["mcp_servers"][SERVER_NAME]["command"] == r"C:\Program Files\rea\rea-desktop.exe"


def test_status_and_add_to_new_config(tmp_path: Path) -> None:
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    assert claude_desktop_status(cfg) == "no_claude"
    cfg.parent.mkdir()
    assert claude_desktop_status(cfg) == "not_added"
    got = add_to_claude_desktop(cfg)
    assert got == {"result": "added", "backup": None}
    assert claude_desktop_status(cfg) == "added"
    assert add_to_claude_desktop(cfg)["result"] == "unchanged"


def test_add_keeps_other_servers_and_settings_and_backs_up(tmp_path: Path) -> None:
    cfg = tmp_path / "claude_desktop_config.json"
    original = {
        "mcpServers": {"filesystem": {"command": "npx", "args": ["-y", "fs"]}},
        "globalShortcut": "Cmd+Space",
    }
    cfg.write_text(json.dumps(original), encoding="utf-8")
    got = add_to_claude_desktop(cfg)
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data["globalShortcut"] == "Cmd+Space"
    assert data["mcpServers"]["filesystem"] == original["mcpServers"]["filesystem"]
    assert data["mcpServers"][SERVER_NAME] == server_entry()
    assert got["backup"] and json.loads(Path(got["backup"]).read_text(encoding="utf-8")) == original


def test_outdated_entry_is_updated(tmp_path: Path) -> None:
    cfg = tmp_path / "claude_desktop_config.json"
    cfg.write_text(
        json.dumps({"mcpServers": {SERVER_NAME: {"command": "/old/path", "args": ["mcp"]}}}), encoding="utf-8"
    )
    assert claude_desktop_status(cfg) == "outdated"
    assert add_to_claude_desktop(cfg)["result"] == "updated"
    assert claude_desktop_status(cfg) == "added"


def test_broken_config_is_never_overwritten(tmp_path: Path) -> None:
    cfg = tmp_path / "claude_desktop_config.json"
    cfg.write_text('{"mcpServers": {broken', encoding="utf-8")
    with pytest.raises(ClaudeConfigError):
        add_to_claude_desktop(cfg)
    assert cfg.read_text(encoding="utf-8") == '{"mcpServers": {broken'
    assert not list(tmp_path.glob("*.bak-*"))


def test_last_seen_roundtrip(tmp_path: Path) -> None:
    assert last_seen(tmp_path) is None
    touch_last_seen(tmp_path / "dữ liệu")
    assert last_seen(tmp_path / "dữ liệu")
