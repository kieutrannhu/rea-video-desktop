"""Local web UI served to the pywebview window. Only listens on 127.0.0.1 and requires a per-run token."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from rea_desktop.core.i18n import current_lang, set_lang, strings, t
from rea_desktop.core.paths import app_paths
from rea_desktop.web.context import WebContext
from rea_desktop.web.pages import build_router

HERE = Path(__file__).parent
TOKEN_COOKIE = "rd_token"
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
UNAUTHORIZED = "unauthorized: open rea-desktop from its own window / hay mo rea-desktop tu cua so cua app"


class TokenMiddleware(BaseHTTPMiddleware):
    """Rejects other hosts (DNS rebinding) and requests without the run token.

    The window opens `/?token=...` once; that sets an HttpOnly cookie and redirects to a clean URL.
    """

    def __init__(self, app: Any, token: str) -> None:
        super().__init__(app)
        self.token = token

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        host = (request.headers.get("host") or "").rsplit(":", 1)[0]
        if host not in ALLOWED_HOSTS:
            return PlainTextResponse("forbidden host", status_code=403)
        origin = request.headers.get("origin")
        if origin and origin.split("://", 1)[-1] != request.headers.get("host"):
            # same host AND port: another local server's page must not use the window's cookie
            return PlainTextResponse("forbidden origin", status_code=403)
        query_token = request.query_params.get("token")
        if query_token is not None and secrets.compare_digest(query_token, self.token):
            path = request.url.path
            # "//host" would be a redirect to another site: only plain local paths are kept
            response = RedirectResponse(path if not path.startswith("//") else "/", status_code=303)
            response.set_cookie(TOKEN_COOKIE, self.token, httponly=True, samesite="strict")
            return response
        if not secrets.compare_digest(request.cookies.get(TOKEN_COOKIE, ""), self.token):
            return PlainTextResponse(UNAUTHORIZED, status_code=401, media_type="text/plain; charset=utf-8")
        return await call_next(request)


def create_app(token: str, ctx: WebContext | None = None) -> FastAPI:
    app = FastAPI(title="rea-desktop", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TokenMiddleware, token=token)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    ctx = ctx or WebContext(paths=app_paths())
    app.include_router(build_router(ctx))
    templates = Jinja2Templates(directory=HERE / "templates")

    @app.exception_handler(StarletteHTTPException)
    async def friendly_errors(request: Request, exc: StarletteHTTPException) -> Response:
        # htmx calls and file downloads keep a plain answer; pages get a Vietnamese screen with a way back
        if request.headers.get("hx-request") or request.method != "GET" or "/files/" in request.url.path:
            return PlainTextResponse(str(exc.detail), status_code=exc.status_code)
        key = "err_not_found" if exc.status_code == 404 else "err_generic"
        set_lang(ctx.settings().ui_language)
        return templates.TemplateResponse(
            request,
            "error.html",
            {
                "t": strings(),
                "lang": current_lang(),
                "active": "",
                "sidebar_collapsed": False,
                "text": t(key),
                "job": None,
            },
            status_code=exc.status_code,
        )

    return app
