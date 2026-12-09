"""Connecting AI apps to rea-desktop's MCP server: the command to run, ready-to-paste config for each app,
and one-click "add" for Claude Desktop, Claude Code and Codex that keeps every other setting and server.

Users are not expected to open a config file: each app gets a button. The pasteable snippets stay as a
fallback."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from rea_desktop.core.errors import ReaDesktopError
from rea_desktop.core.fileio import write_text_atomic

SERVER_NAME = "rea-desktop"
WINDOWS_CLI_EXE = "rea-desktop-cli.exe"  # console build of the same app (packaging/rea-desktop.spec)


class ClaudeConfigError(ReaDesktopError):
    code = "claude_config_invalid"


class CodexConfigError(ReaDesktopError):
    code = "codex_config_invalid"


class ClaudeCodeError(ReaDesktopError):
    code = "claude_code_failed"


Status = Literal["missing", "not_added", "outdated", "added"]
CONFIG_NAME = "claude_desktop_config.json"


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


def _home(home: Path | None) -> Path:
    return home if home is not None else Path.home()


def claude_desktop_config_candidates(
    platform: str | None = None, env: Mapping[str, str] | None = None, home: Path | None = None
) -> list[Path]:
    """Where Claude Desktop may keep its config, most likely first.

    Windows has two kinds of install. The Microsoft Store / MSIX package redirects the app's
    %APPDATA% into %LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Roaming, and only reads that copy;
    the classic installer reads %APPDATA%\\Claude.
    """
    platform = platform or sys.platform
    env = os.environ if env is None else env
    h = _home(home)
    if platform == "win32":
        local = Path(env.get("LOCALAPPDATA") or h / "AppData" / "Local")
        roaming = Path(env.get("APPDATA") or h / "AppData" / "Roaming")
        packages = local / "Packages"
        msix = sorted(packages.glob("Claude_*")) if packages.is_dir() else []
        return [
            *(pkg / "LocalCache" / "Roaming" / "Claude" / CONFIG_NAME for pkg in msix),
            roaming / "Claude" / CONFIG_NAME,
        ]
    if platform == "darwin":
        return [h / "Library" / "Application Support" / "Claude" / CONFIG_NAME]
    return [Path(env.get("XDG_CONFIG_HOME") or h / ".config") / "Claude" / CONFIG_NAME]


def claude_desktop_config_path(
    platform: str | None = None, env: Mapping[str, str] | None = None, home: Path | None = None
) -> Path:
    """The config file Claude Desktop actually reads: an existing file first, then an existing folder, then
    the first candidate (on Windows an installed Store package wins over the classic location)."""
    candidates = claude_desktop_config_candidates(platform, env, home)
    for test in (Path.is_file, lambda p: p.parent.is_dir()):
        for c in candidates:
            if test(c):
                return c
    return candidates[0]


def claude_desktop_installed(path: Path) -> bool:
    """Claude Desktop is on this computer: its config folder exists, or (Windows Store package, never
    opened yet) the package folder does."""
    if path.parent.is_dir():
        return True
    parts = path.parts
    return "Packages" in parts and Path(*parts[: parts.index("Packages") + 2]).is_dir()


def server_entry() -> dict[str, Any]:
    command, args = mcp_command()
    return {"command": command, "args": args}


def claude_desktop_snippet() -> str:
    return json.dumps({"mcpServers": {SERVER_NAME: server_entry()}}, ensure_ascii=False, indent=2)


def claude_code_command() -> str:
    command, args = mcp_command()
    quote = (lambda s: f'"{s}"') if os.name == "nt" else shlex.quote
    return " ".join(["claude", "mcp", "add", SERVER_NAME, "--scope", "user", "--", quote(command), *args])


def _toml_str(value: str) -> str:
    # a JSON string is a valid TOML basic string: backslashes and quotes (e.g. C:\\Users\\O'Brien) are escaped
    return json.dumps(value, ensure_ascii=False)


def codex_snippet() -> str:
    command, args = mcp_command()
    return (
        f"[mcp_servers.{SERVER_NAME}]\ncommand = {_toml_str(command)}\n"
        f"args = [{', '.join(_toml_str(a) for a in args)}]\n"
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
    if not claude_desktop_installed(path):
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


# ---- Claude Code: through its own command line --------------------------------------------------------


def claude_code_config_path(home: Path | None = None) -> Path:
    return _home(home) / ".claude.json"  # where `claude mcp add --scope user` stores servers


def find_claude_cli(
    platform: str | None = None, env: Mapping[str, str] | None = None, home: Path | None = None
) -> Path | None:
    """The `claude` command. Apps opened from the Dock / Start menu get a short PATH, so also look where
    the official installers put it."""
    platform = platform or sys.platform
    env = os.environ if env is None else env
    h = _home(home)
    names = ["claude.exe", "claude.cmd"] if platform == "win32" else ["claude"]
    for name in names:
        found = shutil.which(name, path=env.get("PATH"))
        if found:
            return Path(found)
    dirs = [h / ".local" / "bin", h / ".claude" / "local"]
    if platform == "win32":
        dirs.append(Path(env.get("APPDATA") or h / "AppData" / "Roaming") / "npm")
    else:
        dirs += [Path("/opt/homebrew/bin"), Path("/usr/local/bin"), h / ".npm-global" / "bin"]
    for d in dirs:
        for name in names:
            if (d / name).is_file():
                return d / name
    return None


def _same_entry(found: Any) -> bool:
    entry = server_entry()
    return (
        isinstance(found, dict)
        and found.get("command") == entry["command"]
        and found.get("args") == entry["args"]
    )


def claude_code_status(cli: Path | None, config: Path) -> Status:
    if cli is None:
        return "missing"
    try:
        servers = json.loads(config.read_text(encoding="utf-8")).get("mcpServers") or {}
    except (OSError, ValueError, AttributeError):
        return "not_added"
    if not isinstance(servers, dict) or SERVER_NAME not in servers:
        return "not_added"
    return "added" if _same_entry(servers[SERVER_NAME]) else "outdated"


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False
    )


def add_to_claude_code(
    cli: Path, run: Callable[[list[str]], subprocess.CompletedProcess[str]] | None = None
) -> None:
    """`claude mcp add` for this user (all projects). An old entry is removed first so a moved app is fixed."""
    run = run or _run
    command, args = mcp_command()
    run([str(cli), "mcp", "remove", SERVER_NAME, "--scope", "user"])  # fine if it was not there
    got = run([str(cli), "mcp", "add", SERVER_NAME, "--scope", "user", "--", command, *args])
    if got.returncode != 0:
        detail = (got.stderr or got.stdout or "").strip()[-300:]
        raise ClaudeCodeError(
            f"Claude Code chưa thêm được rea-desktop ({detail or got.returncode}). Hãy dán lệnh bên dưới vào cửa sổ dòng lệnh."
        )


# ---- Codex (and ChatGPT desktop, which shares its config) --------------------------------------------


def codex_config_path(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    env = os.environ if env is None else env
    base = Path(env["CODEX_HOME"]) if env.get("CODEX_HOME") else _home(home) / ".codex"
    return base / "config.toml"


def _read_toml(path: Path) -> tuple[str, dict[str, Any]]:
    if not path.is_file():
        return "", {}
    text = path.read_text(encoding="utf-8")
    try:
        return text, tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise CodexConfigError(
            f"File cấu hình Codex ({path}) đang có lỗi định dạng. App không sửa để tránh làm mất cấu hình "
            "của bạn; hãy dán đoạn cấu hình bằng tay."
        ) from exc


def codex_status(path: Path) -> Status:
    if not path.parent.is_dir():
        return "missing"
    try:
        _, data = _read_toml(path)
    except CodexConfigError:
        return "not_added"
    found = (data.get("mcp_servers") or {}).get(SERVER_NAME)
    if found is None:
        return "not_added"
    return "added" if _same_entry(found) else "outdated"


# [mcp_servers.rea-desktop], [mcp_servers."rea-desktop"] and sub-tables such as [mcp_servers.rea-desktop.env]
_OUR_TABLE = re.compile(
    r'^\s*\[\s*mcp_servers\s*\.\s*("rea-desktop"|\'rea-desktop\'|rea-desktop)\s*(\.[^\]]*)?\]\s*(#.*)?$'
)
_ANY_TABLE = re.compile(r"^\s*\[")


def _without_our_tables(text: str) -> str:
    out: list[str] = []
    skipping = False
    for line in text.splitlines(keepends=True):
        if _OUR_TABLE.match(line):
            skipping = True
            continue
        if skipping and _ANY_TABLE.match(line):
            skipping = False
        if not skipping:
            out.append(line)
    return "".join(out)


def add_to_codex(path: Path) -> dict[str, str | None]:
    """Add or replace only our [mcp_servers.rea-desktop] table in Codex's config.toml; a copy of the old
    file is kept next to it and the result is checked to parse before it is written."""
    text, data = _read_toml(path)
    if _same_entry((data.get("mcp_servers") or {}).get(SERVER_NAME)):
        return {"result": "unchanged", "backup": None}
    action = "updated" if SERVER_NAME in (data.get("mcp_servers") or {}) else "added"
    kept = _without_our_tables(text).rstrip()
    new_text = (kept + "\n\n" if kept else "") + codex_snippet()
    try:
        check = tomllib.loads(new_text)
    except tomllib.TOMLDecodeError:
        check = {}
    if not _same_entry((check.get("mcp_servers") or {}).get(SERVER_NAME)):
        # e.g. our server written inline (mcp_servers = { ... }): do not guess, ask for a manual edit
        raise CodexConfigError(
            f"Không tự sửa được file cấu hình Codex ({path}). Hãy dán đoạn cấu hình bên dưới bằng tay."
        )
    backup: Path | None = None
    if path.is_file():
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        backup = path.with_name(f"{path.name}.bak-rea-desktop-{stamp}")
        backup.write_bytes(path.read_bytes())
    write_text_atomic(path, new_text)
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
