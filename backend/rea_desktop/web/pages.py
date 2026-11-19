"""Pages of the window: Analyze, Progress, (basic) Result, History, sidebar. Business logic stays in core/.

Handlers read urlencoded bodies themselves (no python-multipart dependency) and open one JobStore per
request. Responses to htmx requests use the HX-Redirect header instead of HTTP redirects.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from rea_desktop.core.errors import InvalidJobStateError, JobNotFoundError, ReaDesktopError
from rea_desktop.core.i18n import local_time, made_label, stage_label, strings
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import Job, JobOptions, JobStatus
from rea_desktop.web.context import WebContext

HERE = Path(__file__).parent
STAGES = ["shots", "stems", "text", "classify", "speech", "report"]
RECENT_ON_HOME = 3
HISTORY_LIMIT = 200


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    s = round(seconds)
    return f"{s // 60}:{s % 60:02d}"


def fmt_size(n: int | None) -> str:
    if not n:
        return "—"
    mb = n / 1_000_000
    return f"{mb:.0f} MB" if mb >= 10 else f"{mb:.1f} MB"


def made_mix(job: Job) -> list[tuple[str, str, float]]:
    """[(label, display name, ratio)] largest first, for the bar and legend."""
    items = sorted((job.made_summary or {}).items(), key=lambda kv: -kv[1])
    return [(k, made_label(k), v) for k, v in items if v >= 0.005]


async def form(request: Request) -> dict[str, str]:
    body = (await request.body()).decode("utf-8")
    return {k: v[-1] for k, v in parse_qs(body, keep_blank_values=True).items()}


def hx_redirect(request: Request, url: str) -> Response:
    if request.headers.get("hx-request"):
        return Response(status_code=204, headers={"HX-Redirect": url})
    return RedirectResponse(url, status_code=303)


def build_router(ctx: WebContext) -> APIRouter:
    router = APIRouter()
    templates = Jinja2Templates(directory=HERE / "templates")
    env = templates.env
    env.filters.update(
        local_time=lambda v: local_time(v) if v else "—",
        duration=fmt_duration,
        size=fmt_size,
        stage=stage_label,
        pct=lambda v: f"{(v or 0):.0%}",
    )
    env.globals.update(made_mix=made_mix, STAGES=STAGES)

    def page(request: Request, name: str, active: str, status_code: int = 200, **data: Any) -> HTMLResponse:
        settings = ctx.settings()
        base = {"t": strings(), "active": active, "sidebar_collapsed": settings.ui.sidebar_collapsed}
        return templates.TemplateResponse(request, name, {**base, **data}, status_code=status_code)

    def partial(request: Request, name: str, **data: Any) -> HTMLResponse:
        return templates.TemplateResponse(request, name, {"t": strings(), **data})

    def get_job(store: JobStore, job_id: str) -> Job:
        try:
            return store.get(job_id)
        except JobNotFoundError as exc:
            raise HTTPException(404, exc.message) from exc

    # ---- Analyze (S1) -------------------------------------------------------------------------------

    @router.get("/", response_class=HTMLResponse)
    async def analyze_page(request: Request) -> HTMLResponse:
        with ctx.store() as store:
            recent = store.list(limit=RECENT_ON_HOME)
        return page(request, "analyze.html", "analyze", recent=recent, vlm_ok=ctx.vlm_configured())

    @router.post("/jobs")
    async def create_job(request: Request) -> Response:
        f = await form(request)
        path = (f.get("path") or "").strip()
        if not path:
            return partial(request, "partials/flash.html", kind="err", text=strings()["err_no_video"])
        mode = f.get("prompt_mode", "claude")
        if mode == "vlm" and not ctx.vlm_configured():
            return partial(request, "partials/flash.html", kind="err", text=strings()["err_vlm_missing"])
        options = JobOptions(use_vlm=mode == "vlm")
        try:
            with ctx.store() as store:
                job, created = store.create(Path(path), options, force=f.get("force") == "1")
        except ReaDesktopError as exc:
            return partial(request, "partials/flash.html", kind="err", text=exc.message)
        if not created:
            return partial(request, "partials/duplicate.html", job=job, path=path, mode=mode)
        return hx_redirect(request, f"/jobs/{job.id}")

    # ---- Progress (S2) and basic result -------------------------------------------------------------

    @router.get("/jobs/{job_id}", response_class=HTMLResponse)
    async def job_page(request: Request, job_id: str) -> HTMLResponse:
        with ctx.store() as store:
            job = get_job(store, job_id)
            out_dir = store.job_dir(job_id)
        if job.status is JobStatus.DONE:
            video_missing = not Path(job.video_path).is_file()
            return page(
                request, "result_basic.html", "history", job=job, out_dir=out_dir, video_missing=video_missing
            )
        return page(request, "progress.html", "analyze", job=job)

    @router.get("/jobs/{job_id}/progress", response_class=HTMLResponse)
    async def job_progress(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            job = get_job(store, job_id)
        if job.status.finished:
            return hx_redirect(request, f"/jobs/{job_id}")
        return partial(request, "partials/progress.html", job=job)

    @router.post("/jobs/{job_id}/cancel")
    async def cancel_job(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            get_job(store, job_id)
            # Already finished: the page reload shows the final state.
            with contextlib.suppress(InvalidJobStateError):
                store.request_cancel(job_id)
        return hx_redirect(request, f"/jobs/{job_id}")

    @router.post("/jobs/{job_id}/retry")
    async def retry_job(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            old = get_job(store, job_id)
            try:
                job, _ = store.create(Path(old.video_path), old.options, force=True)
            except ReaDesktopError as exc:
                return partial(request, "partials/flash.html", kind="err", text=exc.message)
        return hx_redirect(request, f"/jobs/{job.id}")

    @router.post("/jobs/{job_id}/open-folder")
    async def open_folder(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            get_job(store, job_id)
            folder = store.job_dir(job_id)
        ctx.open_folder(folder)
        return Response(status_code=204)

    @router.post("/jobs/{job_id}/delete")
    async def delete_job(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            get_job(store, job_id)
            try:
                store.delete(job_id)
            except (InvalidJobStateError, OSError) as exc:
                text = exc.message if isinstance(exc, ReaDesktopError) else strings()["err_delete_failed"]
                return partial(request, "partials/flash.html", kind="err", text=text)
        return hx_redirect(request, "/history?deleted=1")

    # ---- History (S4) -------------------------------------------------------------------------------

    @router.get("/history", response_class=HTMLResponse)
    async def history_page(request: Request) -> HTMLResponse:
        q = (request.query_params.get("q") or "").strip()
        with ctx.store() as store:
            jobs = store.list(limit=HISTORY_LIMIT, name_like=q or None)
            total = sum(j.result_bytes or 0 for j in store.list(limit=100_000))
        data = {"jobs": jobs, "q": q, "total": total, "deleted": request.query_params.get("deleted") == "1"}
        if request.headers.get("hx-request") and request.headers.get("hx-target") == "history-rows":
            return partial(request, "partials/history_rows.html", **data)
        return page(request, "history.html", "history", data_dir=ctx.paths.data, **data)

    # ---- Sidebar and UI state -----------------------------------------------------------------------

    @router.get("/sidebar/running", response_class=HTMLResponse)
    async def sidebar_running(request: Request) -> HTMLResponse:
        with ctx.store() as store:
            active = [j for j in store.list(limit=50) if not j.status.finished]
        running = next((j for j in active if j.status is JobStatus.RUNNING), None)
        queued = sum(1 for j in active if j.status is JobStatus.QUEUED)
        return partial(request, "partials/sidebar_running.html", running=running, queued=queued)

    @router.post("/ui/sidebar")
    async def set_sidebar(request: Request) -> Response:
        f = await form(request)
        settings = ctx.settings()
        settings.ui.sidebar_collapsed = f.get("collapsed") == "1"
        ctx.save_settings(settings)
        return Response(status_code=204)

    # ---- Not built yet (later features) -------------------------------------------------------------

    @router.get("/connect", response_class=HTMLResponse)
    async def connect_page(request: Request) -> HTMLResponse:
        return page(request, "coming_soon.html", "connect", title=strings()["nav_connect"])

    @router.get("/settings", response_class=HTMLResponse)
    async def settings_page(request: Request) -> HTMLResponse:
        return page(request, "coming_soon.html", "settings", title=strings()["nav_settings"])

    return router
