"""A tiny OpenAI-compatible endpoint on 127.0.0.1 for tests: no real VLM, no network, no cost."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass
class FakeVlm:
    base_url: str
    good_key: str = "sk-test-good"
    mode: str = "ok"  # ok | 404 | 429 | garbage | gemini_bad_key | slow
    requests: list[dict[str, Any]] = field(default_factory=list)


@contextmanager
def fake_vlm() -> Iterator[FakeVlm]:
    state: dict[str, FakeVlm] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - keep test output clean
            pass

        def do_POST(self) -> None:  # noqa: N802 - http.server API
            fv = state["fv"]
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            fv.requests.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
            if fv.mode == "slow":
                time.sleep(2)
            if fv.mode == "gemini_bad_key":
                self._send(
                    400,
                    {
                        "error": {
                            "code": 400,
                            "message": "API key not valid. Please pass a valid API key.",
                            "status": "INVALID_ARGUMENT",
                        }
                    },
                )
            elif self.headers.get("Authorization") != f"Bearer {fv.good_key}":
                self._send(401, {"error": "bad key"})
            elif fv.mode == "404":
                self._send(404, {"error": "no such model"})
            elif fv.mode == "429":
                self._send(429, {"error": "quota"})
            elif fv.mode == "garbage":
                self._send(200, {"hello": "world"})
            else:
                self._send(200, {"choices": [{"message": {"role": "assistant", "content": "ok"}}]})

        def _send(self, code: int, payload: dict[str, Any]) -> None:
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state["fv"] = FakeVlm(base_url=f"http://127.0.0.1:{server.server_port}/v1")
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield state["fv"]
    finally:
        server.shutdown()
