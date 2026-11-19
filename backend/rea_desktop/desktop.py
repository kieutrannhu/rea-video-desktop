"""Desktop window: run the local web UI on 127.0.0.1 (random port, per-run token) and show it in pywebview."""

from __future__ import annotations

import logging
import secrets
import socket
import threading
import time

import uvicorn

from rea_desktop.web.app import create_app

log = logging.getLogger(__name__)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_server(token: str) -> tuple[uvicorn.Server, int]:
    port = _free_port()
    config = uvicorn.Config(create_app(token), host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, name="web", daemon=True).start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("local web server did not start within 10 s")
        time.sleep(0.05)
    return server, port


def run_desktop() -> int:
    import webview

    token = secrets.token_urlsafe(32)
    server, port = start_server(token)
    webview.create_window(
        "rea-desktop", f"http://127.0.0.1:{port}/?token={token}", width=1200, height=800, min_size=(1024, 700)
    )
    try:
        webview.start()
    finally:
        server.should_exit = True
    return 0
