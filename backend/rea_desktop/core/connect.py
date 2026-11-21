"""Connecting AI apps to rea-desktop's MCP server: the command to run, ready-to-paste config for each app,
and a careful "add to Claude Desktop" that backs the file up and keeps every other server."""

from __future__ import annotations

import json
import os
import shlex
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from rea_desktop.core.errors import ReaDesktopError
from rea_desktop.core.fileio import write_text_atomic

SERVER_NAME = "rea-desktop"
WINDOWS_CLI_EXE = "rea-desktop-cli.exe"  # console build of the same app (packaging/rea-desktop.spec)


class ClaudeConfigError(ReaDesktopError):
    code = "claude_config_invalid"


def mcp_command() -> tuple[str, list[str]]:
    """(command, args) that start our MCP server, for this installation."""
    if getattr(sys, "frozen", False):  # packaged app
        exe = Path(sys.executable)
        # Windows: the window app has no stdin/stdout (GUI program); MCP talks over them, so AI apps
        # start the console twin shipped in the same folder.
        cli = exe.with_name(WINDOWS_CLI_EXE)
        if sys.platform == "win32" and cli.is_file():
            return str(cli), ["mcp"]
        return str(exe), ["mcp"]
    exe = Path(sys.executable)
    script = exe.with_name("rea-desktop.exe" if os.name == "nt" else "rea-desktop")
    if script.is_file():
        return str(script), ["mcp"]
    return str(exe), ["-m", "rea_desktop", "mcp"]


def claude_desktop_config_path() -> Path:
    if sys.platform == "win32":
        return (
            Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
            / "Claude"
            / "claude_desktop_config.json"
        )
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


def server_entry() -> dict[str, Any]:
    command, args = mcp_command()
    return {"command": command, "args": args}


def claude_desktop_snippet() -> str:
    return json.dumps({"mcpServers": {SERVER_NAME: server_entry()}}, ensure_ascii=False, indent=2)


def claude_code_command() -> str:
    command, args = mcp_command()
    quote = (lambda s: f'"{s}"') if os.name == "nt" else shlex.quote
    return " ".join(["claude", "mcp", "add", SERVER_NAME, "--scope", "user", "--", quote(command), *args])


def codex_snippet() -> str:
    command, args = mcp_command()
    # TOML literal strings ('...') keep Windows backslashes as they are.
    return (
        f"[mcp_servers.{SERVER_NAME}]\ncommand = '{command}'\nargs = [{', '.join(repr(a) for a in args)}]\n"
    )


def _read_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except json.JSONDecodeError as exc:
        raise ClaudeConfigError(
            f"File cấu hình Claude Desktop ({path}) đang có lỗi định dạng. App không sửa để tránh làm mất "
            "cấu hình của bạn; hãy dán đoạn cấu hình bằng tay."
        ) from exc
    if not isinstance(data, dict):
        raise ClaudeConfigError(f"File cấu hình Claude Desktop ({path}) không đúng dạng object JSON.")
    return data


def claude_desktop_status(path: Path) -> Literal["no_claude", "not_added", "outdated", "added"]:
    if not path.parent.is_dir():
        return "no_claude"
    try:
        servers = _read_config(path).get("mcpServers") or {}
    except ClaudeConfigError:
        return "not_added"
    current = servers.get(SERVER_NAME) if isinstance(servers, dict) else None
    if not current:
        return "not_added"
    return "added" if current == server_entry() else "outdated"


def add_to_claude_desktop(path: Path) -> dict[str, str | None]:
    """Add or update only our entry in claude_desktop_config.json. A copy of the old file is kept next
    to it. Every other setting and MCP server stays exactly as it was."""
    data = _read_config(path)
    servers = data.get("mcpServers")
    if servers is None:
        servers = {}
    if not isinstance(servers, dict):
        raise ClaudeConfigError(
            "Mục mcpServers trong cấu hình Claude Desktop không đúng dạng; hãy dán cấu hình bằng tay."
        )
    entry = server_entry()
    if servers.get(SERVER_NAME) == entry:
        return {"result": "unchanged", "backup": None}
    action = "updated" if SERVER_NAME in servers else "added"
    backup: Path | None = None
    if path.is_file():
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        backup = path.with_name(f"{path.name}.bak-rea-desktop-{stamp}")
        backup.write_bytes(path.read_bytes())
    servers[SERVER_NAME] = entry
    data["mcpServers"] = servers
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return {"result": action, "backup": str(backup) if backup else None}


# ---- "last time an AI app used rea-desktop" -------------------------------------------------------

LAST_SEEN_FILE = "mcp_last_seen"


def touch_last_seen(data_dir: Path) -> None:
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / LAST_SEEN_FILE).write_text(
            datetime.now(UTC).isoformat(timespec="seconds"), encoding="utf-8"
        )
    except OSError:
        pass  # a missing marker only hides "last seen" on the Connect screen


def last_seen(data_dir: Path) -> str | None:
    try:
        text = (data_dir / LAST_SEEN_FILE).read_text(encoding="utf-8").strip()
        datetime.fromisoformat(text)
        return text
    except (OSError, ValueError):
        return None
