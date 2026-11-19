from __future__ import annotations

from fastapi.testclient import TestClient

from rea_desktop.web.app import TOKEN_COOKIE, create_app

TOKEN = "test-token"


def client() -> TestClient:
    return TestClient(create_app(TOKEN), base_url="http://127.0.0.1")


def test_rejects_without_token() -> None:
    assert client().get("/").status_code == 401


def test_rejects_wrong_token() -> None:
    c = client()
    c.cookies.set(TOKEN_COOKIE, "wrong")
    assert c.get("/").status_code == 401
    assert c.get("/?token=wrong", follow_redirects=False).status_code == 401


def test_rejects_foreign_host() -> None:
    c = TestClient(create_app(TOKEN), base_url="http://evil.example")
    assert c.get(f"/?token={TOKEN}").status_code == 403


def test_token_in_query_sets_cookie_then_page_renders_vietnamese() -> None:
    c = client()
    r = c.get(f"/?token={TOKEN}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    page = c.get("/")
    assert page.status_code == 200
    assert "Khung dự án đã chạy" in page.text
    assert "ac47077" in page.text


def test_static_needs_token_too() -> None:
    assert client().get("/static/app.css").status_code == 401
