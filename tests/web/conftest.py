from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rea_desktop.core.paths import AppPaths
from rea_desktop.web.app import TOKEN_COOKIE, create_app
from rea_desktop.web.context import WebContext

TOKEN = "test-token"


class Opened:
    def __init__(self) -> None:
        self.paths: list[Path] = []

    def __call__(self, path: Path) -> None:
        self.paths.append(path)


@pytest.fixture
def opened() -> Opened:
    return Opened()


@pytest.fixture
def ctx(tmp_paths: AppPaths, opened: Opened) -> WebContext:
    return WebContext(paths=tmp_paths, open_folder=opened, vlm_configured=lambda: False)


@pytest.fixture
def client(ctx: WebContext) -> TestClient:
    c = TestClient(create_app(TOKEN, ctx), base_url="http://127.0.0.1")
    c.cookies.set(TOKEN_COOKIE, TOKEN)
    return c


HX = {"HX-Request": "true"}
