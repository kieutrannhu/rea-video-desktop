from __future__ import annotations

from fastapi.testclient import TestClient

from rea_desktop.web.app import TOKEN_COOKIE, create_app
from rea_desktop.web.context import WebContext
from tests.web.conftest import TOKEN


def anon(ctx: WebContext, base: str = "http://127.0.0.1") -> TestClient:
    return TestClient(create_app(TOKEN, ctx), base_url=base)


def test_rejects_without_token(ctx: WebContext) -> None:
    assert anon(ctx).get("/").status_code == 401


def test_rejects_wrong_token(ctx: WebContext) -> None:
    c = anon(ctx)
    c.cookies.set(TOKEN_COOKIE, "wrong")
    assert c.get("/").status_code == 401
    assert c.get("/?token=wrong", follow_redirects=False).status_code == 401


def test_rejects_foreign_host(ctx: WebContext) -> None:
    assert anon(ctx, "http://evil.example").get(f"/?token={TOKEN}").status_code == 403


def test_rejects_foreign_origin(client: TestClient) -> None:
    r = client.post("/ui/sidebar", content="collapsed=1", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_token_in_query_sets_cookie_then_page_renders_vietnamese(ctx: WebContext) -> None:
    c = anon(ctx)
    r = c.get(f"/?token={TOKEN}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    page = c.get("/")
    assert page.status_code == 200 and "Phân tích video" in page.text


def test_static_needs_token_too(ctx: WebContext) -> None:
    assert anon(ctx).get("/static/app.css").status_code == 401


def test_rejects_other_local_port(client: TestClient) -> None:
    """A page served by another program on 127.0.0.1 must not use the window's cookie."""
    r = client.post("/ui/sidebar", content="collapsed=1", headers={"Origin": "http://127.0.0.1:9999"})
    assert r.status_code == 403


def test_token_redirect_stays_on_this_app(client: TestClient) -> None:
    from tests.web.conftest import TOKEN

    r = client.get(f"//evil.example?token={TOKEN}", follow_redirects=False)
    assert r.headers.get("location", "/").startswith("/") and not r.headers.get("location", "").startswith(
        "//"
    )
