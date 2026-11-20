"""Desktop window: local web UI on 127.0.0.1 (random port, per-run token) shown in pywebview, plus a
worker thread so analyses run inside the app (rules: architecture.md)."""

from __future__ import annotations

import json
import logging
import secrets
import shutil
import socket
import threading
import time
from pathlib import Path
from typing import Any

import uvicorn

from rea_desktop.core.paths import app_paths
from rea_desktop.core.settings import load_settings
from rea_desktop.core.setup import ModelSetup
from rea_desktop.core.worker import BackgroundWorker
from rea_desktop.web.app import create_app
from rea_desktop.web.context import WebContext

log = logging.getLogger(__name__)

VIDEO_TYPES = ("Video (*.mp4;*.mov;*.mkv;*.webm;*.m4v)",)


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


def run_desktop() -> int:
    import webview

    paths = app_paths()
    token = secrets.token_urlsafe(32)
    api = JsApi()
    setup = ModelSetup(paths)
    if setup.needs_setup():
        setup.start()  # first launch: download the models while the window opens
    server, port = start_server(token, WebContext(paths=paths, save_file=api._save_file, setup=setup))
    worker = BackgroundWorker(
        paths, max_running=lambda: load_settings(paths.settings_file).settings.max_concurrent_jobs
    ).start()
    window = webview.create_window(
        "rea-desktop",
        f"http://127.0.0.1:{port}/?token={token}",
        width=1200,
        height=800,
        min_size=(1024, 700),
        js_api=api,
    )
    api._window = window
    try:
        webview.start(_bind_drop, (window,))
    finally:
        worker.stop()
        server.should_exit = True
    return 0
