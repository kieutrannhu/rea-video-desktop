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
    for path in (r"C:\Program Files\rea\rea-desktop.exe", r"C:\Users\O'Brien \"x\"\rea.exe"):
        monkeypatch.setattr(connect, "mcp_command", lambda path=path: (path, ["mcp"]))
        parsed = tomllib.loads(codex_snippet())
        assert parsed["mcp_servers"][SERVER_NAME]["command"] == path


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


# ---- Windows: Microsoft Store (MSIX) install keeps the config under LocalCache -------------------------


def _win_env(tmp_path: Path) -> dict[str, str]:
    return {"LOCALAPPDATA": str(tmp_path / "Local"), "APPDATA": str(tmp_path / "Roaming")}


def test_windows_store_install_config_is_under_localappdata_packages(tmp_path: Path) -> None:
    """Regression (owner's Windows PC): Claude Desktop from the Store reads
    %LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Roaming\\Claude, not %APPDATA%\\Claude."""
    env = _win_env(tmp_path)
    pkg = tmp_path / "Local" / "Packages" / "Claude_pzs8sxrjxfjjc"
    store_cfg = pkg / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json"
    store_cfg.parent.mkdir(parents=True)
    store_cfg.write_text("{}", encoding="utf-8")
    assert connect.claude_desktop_config_path("win32", env, tmp_path) == store_cfg


def test_windows_store_package_never_opened_is_still_detected(tmp_path: Path) -> None:
    env = _win_env(tmp_path)
    pkg = tmp_path / "Local" / "Packages" / "Claude_pzs8sxrjxfjjc"
    pkg.mkdir(parents=True)
    path = connect.claude_desktop_config_path("win32", env, tmp_path)
    assert path == pkg / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json"
    assert claude_desktop_status(path) == "not_added"
    add_to_claude_desktop(path)
    assert claude_desktop_status(path) == "added"


def test_windows_classic_install_uses_roaming(tmp_path: Path) -> None:
    env = _win_env(tmp_path)
    cfg = tmp_path / "Roaming" / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir(parents=True)
    assert connect.claude_desktop_config_path("win32", env, tmp_path) == cfg


def test_windows_existing_config_file_wins_over_empty_package(tmp_path: Path) -> None:
    env = _win_env(tmp_path)
    (tmp_path / "Local" / "Packages" / "Claude_x").mkdir(parents=True)
    cfg = tmp_path / "Roaming" / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("{}", encoding="utf-8")
    assert connect.claude_desktop_config_path("win32", env, tmp_path) == cfg


def test_windows_nothing_installed(tmp_path: Path) -> None:
    path = connect.claude_desktop_config_path("win32", _win_env(tmp_path), tmp_path)
    assert path == tmp_path / "Roaming" / "Claude" / "claude_desktop_config.json"
    assert claude_desktop_status(path) == "no_claude"


def test_mac_config_path(tmp_path: Path) -> None:
    assert connect.claude_desktop_config_path("darwin", {}, tmp_path) == (
        tmp_path / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    )


# ---- Claude Code ---------------------------------------------------------------------------------------


def test_claude_cli_found_outside_path(tmp_path: Path) -> None:
    """Apps opened from the Dock get a short PATH; the native installer puts claude in ~/.local/bin."""
    cli = tmp_path / ".local" / "bin" / "claude"
    cli.parent.mkdir(parents=True)
    cli.touch()
    assert connect.find_claude_cli("darwin", {"PATH": ""}, tmp_path) == cli
    assert connect.find_claude_cli("darwin", {"PATH": ""}, tmp_path / "nobody") in (
        None,
        Path("/opt/homebrew/bin/claude"),
        Path("/usr/local/bin/claude"),
    )


def test_claude_code_status(tmp_path: Path) -> None:
    cfg = tmp_path / ".claude.json"
    cli = tmp_path / "claude"
    assert connect.claude_code_status(None, cfg) == "missing"
    assert connect.claude_code_status(cli, cfg) == "not_added"
    cfg.write_text(
        json.dumps({"mcpServers": {SERVER_NAME: {"type": "stdio", **server_entry(), "env": {}}}}),
        encoding="utf-8",
    )
    assert connect.claude_code_status(cli, cfg) == "added"
    cfg.write_text(
        json.dumps({"mcpServers": {SERVER_NAME: {"command": "/old/rea", "args": ["mcp"]}}}), encoding="utf-8"
    )
    assert connect.claude_code_status(cli, cfg) == "outdated"
    cfg.write_text("not json", encoding="utf-8")
    assert connect.claude_code_status(cli, cfg) == "not_added"


def test_add_to_claude_code_runs_remove_then_add(tmp_path: Path) -> None:
    import subprocess

    calls: list[list[str]] = []

    def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 1 if argv[2] == "remove" else 0, "", "")

    connect.add_to_claude_code(tmp_path / "claude", run)
    command, args = mcp_command()
    assert calls[0][1:3] == ["mcp", "remove"]
    assert calls[1][1:] == ["mcp", "add", SERVER_NAME, "--scope", "user", "--", command, *args]


def test_add_to_claude_code_reports_failure(tmp_path: Path) -> None:
    import subprocess

    def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 1, "", "boom")

    with pytest.raises(connect.ClaudeCodeError, match="boom"):
        connect.add_to_claude_code(tmp_path / "claude", run)


# ---- Codex ---------------------------------------------------------------------------------------------


def test_codex_add_to_new_and_existing_config(tmp_path: Path) -> None:
    cfg = tmp_path / ".codex" / "config.toml"
    assert connect.codex_status(cfg) == "missing"
    cfg.parent.mkdir()
    assert connect.codex_status(cfg) == "not_added"
    assert connect.add_to_codex(cfg) == {"result": "added", "backup": None}
    assert connect.codex_status(cfg) == "added"
    assert connect.add_to_codex(cfg)["result"] == "unchanged"


def test_codex_replaces_only_our_tables_and_backs_up(tmp_path: Path) -> None:
    cfg = tmp_path / "config.toml"
    original = (
        'model = "o3"\n\n'
        '[mcp_servers."rea-desktop"]\ncommand = "/old/rea"\nargs = ["mcp"]\n\n'
        '[mcp_servers."rea-desktop".env]\nA = "1"\n\n'
        '[mcp_servers.other]\ncommand = "x"\n'
    )
    cfg.write_text(original, encoding="utf-8")
    assert connect.codex_status(cfg) == "outdated"
    got = connect.add_to_codex(cfg)
    assert got["result"] == "updated" and got["backup"]
    assert Path(got["backup"]).read_text(encoding="utf-8") == original
    data = tomllib.loads(cfg.read_text(encoding="utf-8"))
    assert data["model"] == "o3" and data["mcp_servers"]["other"] == {"command": "x"}
    assert data["mcp_servers"][SERVER_NAME] == server_entry()


def test_codex_broken_or_inline_config_is_never_overwritten(tmp_path: Path) -> None:
    cfg = tmp_path / "config.toml"
    cfg.write_text("model = ", encoding="utf-8")
    with pytest.raises(connect.CodexConfigError):
        connect.add_to_codex(cfg)
    assert cfg.read_text(encoding="utf-8") == "model = "
    inline = 'mcp_servers = { rea-desktop = { command = "/old", args = ["mcp"] } }\n'
    cfg.write_text(inline, encoding="utf-8")
    with pytest.raises(connect.CodexConfigError):
        connect.add_to_codex(cfg)
    assert cfg.read_text(encoding="utf-8") == inline


def test_codex_home_env(tmp_path: Path) -> None:
    assert connect.codex_config_path({"CODEX_HOME": str(tmp_path)}, Path("/x")) == tmp_path / "config.toml"
