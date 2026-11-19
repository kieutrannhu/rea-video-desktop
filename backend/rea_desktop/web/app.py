"""Local web UI served to the pywebview window. Only listens on 127.0.0.1 and requires a per-run token."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from rea_desktop.core.paths import app_paths
from rea_desktop.web.context import WebContext
from rea_desktop.web.pages import build_router

HERE = Path(__file__).parent
TOKEN_COOKIE = "rd_token"
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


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
        if origin and origin.split("://", 1)[-1].rsplit(":", 1)[0] not in ALLOWED_HOSTS:
            return PlainTextResponse("forbidden origin", status_code=403)
        query_token = request.query_params.get("token")
        if query_token is not None and secrets.compare_digest(query_token, self.token):
            response = RedirectResponse(request.url.path, status_code=303)
            response.set_cookie(TOKEN_COOKIE, self.token, httponly=True, samesite="strict")
            return response
        if not secrets.compare_digest(request.cookies.get(TOKEN_COOKIE, ""), self.token):
            return PlainTextResponse("unauthorized", status_code=401)
        return await call_next(request)


def create_app(token: str, ctx: WebContext | None = None) -> FastAPI:
    app = FastAPI(title="rea-desktop", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TokenMiddleware, token=token)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    app.include_router(build_router(ctx or WebContext(paths=app_paths())))
    return app
