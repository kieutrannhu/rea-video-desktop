"""Desktop window: local web UI on 127.0.0.1 (random port, per-run token) shown in pywebview, plus a
worker thread so analyses run inside the app (rules: architecture.md)."""

from __future__ import annotations

import json
import logging
import secrets
import shutil
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

import uvicorn

from rea_desktop.core.paths import app_paths
from rea_desktop.core.settings import load_settings
from rea_desktop.core.setup import ModelSetup
from rea_desktop.core.update import Updater
from rea_desktop.core.worker import BackgroundWorker
from rea_desktop.web.app import create_app
from rea_desktop.web.context import WebContext

log = logging.getLogger(__name__)

VIDEO_TYPES = ("Video (*.mp4;*.mov;*.mkv;*.webm;*.m4v)", "All files (*.*)")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_server(token: str, ctx: WebContext | None = None) -> tuple[uvicorn.Server, int]:
    port = _free_port()
    config = uvicorn.Config(create_app(token, ctx), host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, name="web", daemon=True).start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("local web server did not start within 10 s")
        time.sleep(0.05)
    return server, port


class JsApi:
    """The only functions the page may call in Python (rules: desktop-ui.md, keep js_api minimal)."""

    def __init__(self) -> None:
        # Underscore: pywebview exposes public attributes to JavaScript, the window object must stay hidden.
        self._window: Any = None

    def pick_video(self) -> str | None:
        import webview

        if self._window is None:
            return None
        got = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=VIDEO_TYPES)
        return str(got[0]) if got else None

    def open_url(self, url: str) -> bool:
        """Open a web link from a report in the default browser: the app window never navigates away."""
        import webbrowser

        if not isinstance(url, str) or not url.lower().startswith(("https://", "http://")):
            return False
        return webbrowser.open(url)

    def _save_file(self, src: Path) -> bool:
        """Native "Save as" for a job file (audio stems, SRT). Called from the web layer only: the leading
        underscore keeps it out of the JavaScript bridge, so a page can never ask to copy an arbitrary path."""
        import webview

        if self._window is None:
            return False
        got = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=src.name)
        if not got:
            return False
        dest = Path(got if isinstance(got, str) else got[0])
        shutil.copy2(src, dest)
        return True


def _on_drop(window: Any, event: dict[str, Any]) -> None:
    files = (event.get("dataTransfer") or {}).get("files") or []
    path = next((f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")), None)
    if path:
        window.evaluate_js(f"window.reaSetVideo && window.reaSetVideo({json.dumps(path)})")


def _bind_drop(window: Any) -> None:
    from webview.dom import DOMEventHandler

    window.dom.document.events.drop += DOMEventHandler(lambda e: _on_drop(window, e), True, True)


# ---- Windows: the window needs the Microsoft Edge WebView2 Runtime ---------------------------------------

WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"
WEBVIEW2_MIN = (86, 0, 622, 0)  # what pywebview's Edge backend needs
# registry keys of the runtime (stable, beta, dev, canary), as checked by pywebview itself
_WEBVIEW2_KEYS = (
    "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}",
    "{2CD8A007-E189-409D-A2C8-9AF4EF3C72AA}",
    "{0D50BFEC-CD6A-4F9A-964C-C7416E3ACB10}",
    "{65C35B14-6C1D-4122-AC46-7148CC9D6497}",
)


def _parse_version(text: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in text.strip().split("."))
    except ValueError:
        return ()


def webview2_ok(read_versions: Any = None) -> bool:
    """True if a WebView2 Runtime new enough for pywebview is installed. Without it pywebview silently
    falls back to the old Internet Explorer engine, which cannot show our interface."""
    versions = (read_versions or _read_webview2_versions)()
    return any(_parse_version(v) >= WEBVIEW2_MIN for v in versions)


def _read_webview2_versions() -> list[str]:
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    places = [
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\EdgeUpdate\Clients"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients"),
    ]
    for hive, base in places:
        for key in _WEBVIEW2_KEYS:
            try:
                with winreg.OpenKey(hive, rf"{base}\{key}") as k:
                    found.append(str(winreg.QueryValueEx(k, "pv")[0]))
            except OSError:
                continue
    return found


def _tell_webview2_missing() -> None:
    import ctypes
    import webbrowser

    from rea_desktop.core.i18n import t

    log.error("WebView2 Runtime missing or too old; window not opened")
    ctypes.windll.user32.MessageBoxW(None, t("webview2_missing"), "rea-desktop", 0x30)  # type: ignore[attr-defined]
    webbrowser.open(WEBVIEW2_URL)


def run_desktop() -> int:
    if sys.platform == "win32" and not webview2_ok():
        _tell_webview2_missing()
        return 1

    import webview

    paths = app_paths()
    token = secrets.token_urlsafe(32)
    api = JsApi()
    setup = ModelSetup(paths)
    if setup.needs_setup():
        setup.start()  # first launch: download the models while the window opens
    settings = lambda: load_settings(paths.settings_file).settings  # noqa: E731
    updater = Updater(paths, settings).start()
    holder: dict[str, Any] = {}
    ctx = WebContext(
        paths=paths,
        save_file=api._save_file,
        setup=setup,
        updater=updater,
        quit_app=lambda: holder["window"].destroy(),
    )
    server, port = start_server(token, ctx)
    worker = BackgroundWorker(paths, max_running=lambda: settings().max_concurrent_jobs).start()
    window = webview.create_window(
        "rea-desktop",
        f"http://127.0.0.1:{port}/?token={token}",
        width=1200,
        height=800,
        min_size=(1024, 700),
        js_api=api,
    )
    api._window = window
    holder["window"] = window
    try:
        # Windows: insist on the Edge engine (checked above), never the Internet Explorer fallback
        webview.start(_bind_drop, (window,), gui="edgechromium" if sys.platform == "win32" else None)
    finally:
        updater.stop()
        worker.stop()
        server.should_exit = True
        _install_on_exit(updater, paths)
    return 0


def _install_on_exit(updater: Updater, paths: Any) -> None:
    from rea_desktop.core.jobs import JobStore

    try:
        store = JobStore(paths)
        try:
            busy = sum(1 for j in store.list(limit=50) if not j.status.finished)
        finally:
            store.close()
    except Exception:
        log.exception("could not count running jobs")
        return
    updater.install_on_exit(busy)
