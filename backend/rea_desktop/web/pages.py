"""Pages of the window: Analyze, Progress, (basic) Result, History, sidebar. Business logic stays in core/.

Handlers read urlencoded bodies themselves (no python-multipart dependency) and open one JobStore per
request. Responses to htmx requests use the HX-Redirect header instead of HTTP redirects.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml as escape_html

from rea_desktop import __version__
from rea_desktop.core import connect, vlm
from rea_desktop.core.errors import InvalidJobStateError, JobNotFoundError, ReaDesktopError
from rea_desktop.core.i18n import (
    LANGS,
    as_lang,
    current_lang,
    job_error_text,
    local_time,
    made_label,
    set_lang,
    stage_label,
    strings,
    t,
)
from rea_desktop.core.info import app_info, notices_text
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import Job, JobOptions, JobStatus
from rea_desktop.core.results import load_result
from rea_desktop.core.setup import SetupSnapshot
from rea_desktop.core.update import RELEASES_PAGE, UpdateError
from rea_desktop.web.context import WebContext

log = logging.getLogger(__name__)

CONNECT_DONE = {"desktop", "desktop_unchanged", "code", "codex", "codex_unchanged"}

HERE = Path(__file__).parent
STAGES = ["shots", "stems", "text", "classify", "speech", "report"]
RECENT_ON_HOME = 3
HTMX_STOP_POLLING = 286  # htmx stops an `every Ns` poll when it gets this status
HISTORY_LIMIT = 200
VLM_CHECK_LIMIT_S = 30  # the whole check, whatever the network does
# Markdown from the core (remake plan) may quote text read from the video: raw HTML stays disabled.
MD = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")


def _image_as_text(renderer: Any, tokens: Any, idx: int, options: Any, env: Any) -> str:
    # Images in the remake plan would load from the internet when the tab opens: show their alt text.
    return escape_html(tokens[idx].content or "")


MD.add_render_rule("image", _image_as_text)


def safe_job_file(job_dir: Path, rel: str) -> Path:
    """A file inside the job folder, or 404. Blocks ../, absolute paths and symlinks pointing outside."""
    root = job_dir.resolve()
    target = (root / rel).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(404)
    return target


def _without_title(markdown: str) -> str:
    """The page already titles the section; drop the file's own '# …' first line."""
    return markdown.split("\n", 1)[1] if markdown.startswith("# ") else markdown


def claude_command(job: Job) -> str:
    return t("claude_command", name=job.video_name, id=job.id)


def _settings_msg(msg: str | None) -> str | None:
    """Only messages the page knows; anything else in the URL shows nothing (not an empty green box)."""
    if not msg:
        return None
    if msg.startswith("rebuilt_") and msg[8:].isdigit():
        return msg
    return msg if f"msg_{msg}" in strings() else None


def clean_pasted_path(text: str) -> str:
    """A path as people paste it: Windows "Copy as path" adds quotes, a macOS Terminal escapes spaces."""
    path = text.strip().strip("\"'").strip()
    if sys.platform != "win32":
        path = path.replace("\\ ", " ")
    return path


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
    async def use_settings_language() -> None:
        # async on purpose: it runs in the request's own task, so the language reaches the handler
        set_lang(ctx.settings().ui_language)

    router = APIRouter(dependencies=[Depends(use_settings_language)])
    templates = Jinja2Templates(directory=HERE / "templates")
    env = templates.env
    env.filters.update(
        local_time=lambda v: local_time(v) if v else "—",
        ts=lambda v: local_time(datetime.fromtimestamp(v, UTC).isoformat()) if v else "—",
        duration=fmt_duration,
        size=fmt_size,
        stage=stage_label,
        pct=lambda v: f"{(v or 0):.0%}",
    )
    env.globals.update(made_mix=made_mix, made_label=made_label, STAGES=STAGES, job_error_text=job_error_text)

    def page(request: Request, name: str, active: str, status_code: int = 200, **data: Any) -> HTMLResponse:
        settings = ctx.settings()
        base = {
            "t": strings(),
            "lang": current_lang(),
            "active": active,
            "sidebar_collapsed": settings.ui.sidebar_collapsed,
        }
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
    async def analyze_page(request: Request) -> Response:
        if ctx.setup is not None and ctx.setup.needs_setup() and not ctx.setup.dismissed:
            return RedirectResponse("/setup?first=1", status_code=303)
        with ctx.store() as store:
            recent = store.list(limit=RECENT_ON_HOME)
        return page(
            request,
            "analyze.html",
            "analyze",
            recent=recent,
            vlm_ok=ctx.vlm_ready(),
            models_ok=ctx.models_ready(),
        )

    # ---- First-run setup (S0) ------------------------------------------------------------------------

    @router.get("/setup", response_class=HTMLResponse)
    async def setup_page(request: Request) -> HTMLResponse:
        if ctx.setup is not None and not ctx.setup.running and not ctx.setup.snapshot().ready:
            ctx.setup.start()  # opening the screen is enough: nothing to click to begin
        return page(
            request,
            "setup.html",
            "",
            snap=_snap(),
            models_dir=ctx.paths.models_dir,
            first=request.query_params.get("first") == "1",
        )

    @router.get("/setup/status", response_class=HTMLResponse)
    async def setup_status(request: Request) -> Response:
        snap = _snap()
        clean = snap is not None and snap.ready and not snap.running and not snap.has_warnings
        if request.query_params.get("auto") == "1" and clean:
            return hx_redirect(request, "/")  # with warnings the user stays to read them, then clicks on
        response = partial(request, "partials/setup_items.html", snap=snap)
        if snap is None or not snap.running:
            response.status_code = HTMX_STOP_POLLING  # nothing will change: keep the buttons still
        return response

    @router.post("/setup/retry")
    async def setup_retry(request: Request) -> Response:
        if ctx.setup is not None:
            ctx.setup.start()
        return hx_redirect(request, "/setup")

    @router.post("/setup/dismiss")
    async def setup_dismiss(request: Request) -> Response:
        if ctx.setup is not None:
            ctx.setup.dismiss()
        return hx_redirect(request, "/")

    def _snap() -> SetupSnapshot | None:
        return ctx.setup.snapshot() if ctx.setup is not None else None

    @router.post("/jobs")
    async def create_job(request: Request) -> Response:
        f = await form(request)
        if not ctx.models_ready():
            return partial(request, "partials/flash.html", kind="err", text=strings()["err_models_missing"])
        path = clean_pasted_path(f.get("path") or "")
        if not path:
            return partial(request, "partials/flash.html", kind="err", text=strings()["err_no_video"])
        mode = f.get("prompt_mode", "claude")
        if mode == "vlm" and not ctx.vlm_ready():
            return partial(request, "partials/flash.html", kind="err", text=strings()["err_vlm_missing"])
        options = JobOptions(use_vlm=mode == "vlm")
        try:
            job, created = await asyncio.to_thread(
                _create, Path(path), options, f.get("force") == "1"
            )  # reads the start of the video: keep the window responsive
        except ReaDesktopError as exc:
            return partial(request, "partials/flash.html", kind="err", text=exc.message)
        if not created and not job.status.finished:  # the same video is already queued or running
            return hx_redirect(request, f"/jobs/{job.id}")
        if not created:
            return partial(request, "partials/duplicate.html", job=job, path=path, mode=mode)
        return hx_redirect(request, f"/jobs/{job.id}")

    def _create(video: Path, options: JobOptions, force: bool) -> tuple[Job, bool]:
        with ctx.store() as store:
            return store.create(video, options, force=force)

    # ---- Progress (S2) and basic result -------------------------------------------------------------

    @router.get("/jobs/{job_id}", response_class=HTMLResponse)
    async def job_page(request: Request, job_id: str) -> HTMLResponse:
        with ctx.store() as store:
            job = get_job(store, job_id)
            out_dir = store.job_dir(job_id)
        if job.status is JobStatus.DONE:
            try:
                result = load_result(out_dir)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                log.warning("result of job %s unreadable: %s", job_id, exc)
                return page(
                    request,
                    "error.html",
                    "history",
                    status_code=500,
                    text=t("err_result_unreadable"),
                    job=job,
                )
            made_counts: dict[str, list[float]] = {}
            for shot in result.shots:
                count = made_counts.setdefault(shot.made or "unknown", [0, 0.0])
                count[0] += 1
                count[1] += shot.end_s - shot.start_s
            return page(
                request,
                "result.html",
                "history",
                job=job,
                result=result,
                made_counts=sorted(made_counts.items(), key=lambda kv: -kv[1][1]),
                remake_html=MD.render(result.remake_md) if result.remake_md else None,
                video_missing=not Path(job.video_path).is_file(),
                can_save=ctx.save_file is not None,
                claude_cmd=claude_command(job),
            )
        return page(request, "progress.html", "analyze", job=job)

    @router.get("/jobs/{job_id}/progress", response_class=HTMLResponse)
    async def job_progress(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            try:
                job = store.get(job_id)
            except JobNotFoundError:  # deleted meanwhile (e.g. by the AI): stop polling
                return Response(status_code=HTMX_STOP_POLLING)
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
            job, _ = await asyncio.to_thread(_create, Path(old.video_path), old.options, True)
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

    @router.get("/jobs/{job_id}/files/{rel:path}")
    async def job_file(request: Request, job_id: str, rel: str) -> FileResponse:
        with ctx.store() as store:
            get_job(store, job_id)
            target = safe_job_file(store.job_dir(job_id), rel)
        return FileResponse(target)

    @router.post("/jobs/{job_id}/save")
    async def save_job_file(request: Request, job_id: str) -> Response:
        f = await form(request)
        with ctx.store() as store:
            get_job(store, job_id)
            target = safe_job_file(store.job_dir(job_id), f.get("rel", ""))
        if ctx.save_file is None:
            raise HTTPException(409, "no native save dialog")
        try:
            # the native dialog waits for the user and the copy may be large: off the server thread
            saved = await asyncio.to_thread(ctx.save_file, target)
        except OSError as exc:
            log.warning("save failed: %s", exc)
            return partial(request, "partials/flash.html", kind="err", text=t("err_save_failed"))
        return (
            partial(request, "partials/flash.html", kind="ok", text=strings()["saved"])
            if saved
            else Response(status_code=204)
        )

    @router.post("/jobs/{job_id}/open-report")
    async def open_report(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            get_job(store, job_id)
            report = safe_job_file(store.job_dir(job_id), "report.html")
        ctx.open_folder(report)  # the OS opens an .html file in the default browser
        return Response(status_code=204)

    @router.post("/jobs/{job_id}/delete")
    async def delete_job(request: Request, job_id: str) -> Response:
        with ctx.store() as store:
            get_job(store, job_id)
        try:
            await asyncio.to_thread(_delete, job_id)  # may wait for Windows to release open files
        except (InvalidJobStateError, OSError) as exc:
            text = exc.message if isinstance(exc, ReaDesktopError) else strings()["err_delete_failed"]
            return partial(request, "partials/flash.html", kind="err", text=text)
        return hx_redirect(request, "/history?deleted=1")

    def _delete(job_id: str) -> None:
        with ctx.store() as store:
            store.delete(job_id)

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
        snap = _snap()
        setup = snap if snap is not None and snap.running else None
        upd = ctx.updater.snapshot() if ctx.updater is not None else None
        update = upd if upd is not None and upd.has_update else None
        return partial(
            request,
            "partials/sidebar_running.html",
            running=running,
            queued=queued,
            setup=setup,
            update=update,
        )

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
        seen = connect.last_seen(ctx.paths.data)
        cli = await asyncio.to_thread(ctx.claude_cli)
        return page(
            request,
            "connect.html",
            "connect",
            is_windows=sys.platform == "win32",
            desktop_status=connect.claude_desktop_status(ctx.claude_config()),
            desktop_config_path=ctx.claude_config(),
            desktop_snippet=connect.claude_desktop_snippet(),
            code_status=connect.claude_code_status(cli, ctx.claude_code_config()),
            code_command=connect.claude_code_command(),
            codex_status=connect.codex_status(ctx.codex_config()),
            codex_config_path=ctx.codex_config(),
            codex_snippet=connect.codex_snippet(),
            last_seen=seen,
            done=done if (done := request.query_params.get("done")) in CONNECT_DONE else None,
        )

    def _connected(request: Request, app: str) -> Response:
        return hx_redirect(request, f"/connect?done={app}")

    @router.post("/connect/claude-desktop")
    async def connect_claude_desktop(request: Request) -> Response:
        try:
            got = connect.add_to_claude_desktop(ctx.claude_config())
        except ReaDesktopError as exc:
            return partial(request, "partials/flash.html", kind="err", text=exc.message)
        return _connected(request, "desktop_unchanged" if got["result"] == "unchanged" else "desktop")

    @router.post("/connect/claude-code")
    async def connect_claude_code(request: Request) -> Response:
        cli = await asyncio.to_thread(ctx.claude_cli)
        if cli is None:
            return partial(request, "partials/flash.html", kind="err", text=t("connect_code_missing"))
        try:
            await asyncio.to_thread(connect.add_to_claude_code, cli)
        except ReaDesktopError as exc:
            return partial(request, "partials/flash.html", kind="err", text=exc.message)
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.warning("claude mcp add failed: %s", exc)
            return partial(request, "partials/flash.html", kind="err", text=t("connect_code_failed"))
        return _connected(request, "code")

    @router.post("/connect/codex")
    async def connect_codex(request: Request) -> Response:
        try:
            got = connect.add_to_codex(ctx.codex_config())
        except ReaDesktopError as exc:
            return partial(request, "partials/flash.html", kind="err", text=exc.message)
        return _connected(request, "codex_unchanged" if got["result"] == "unchanged" else "codex")

    @router.get("/settings", response_class=HTMLResponse)
    async def settings_page(request: Request) -> HTMLResponse:
        settings = ctx.settings()
        with ctx.store() as store:
            used = sum(j.result_bytes or 0 for j in store.list(limit=100_000))
        return page(
            request,
            "settings.html",
            "settings",
            s=settings,
            vlm_status=vlm.status(settings),
            data_dir=ctx.paths.data,
            used=used,
            info=app_info(),
            notices_html=MD.render(_without_title(notices_text())),
            msg=_settings_msg(request.query_params.get("msg")),
        )

    @router.post("/settings/vlm")
    async def save_vlm(request: Request) -> Response:
        f = await form(request)
        settings = ctx.settings()
        enabled = f.get("enabled") == "1"
        base_url = (f.get("base_url") or "").strip()
        model = (f.get("model") or "").strip()
        try:
            if base_url:
                base_url = vlm.normalize_base_url(base_url)
            if enabled and not (base_url and model):
                raise vlm.VlmConfigError(strings()["vlm_need_fields"])
            if f.get("api_key", "").strip():
                vlm.set_api_key(f["api_key"])
            if enabled and vlm.get_api_key() is None:
                raise vlm.VlmConfigError(strings()["vlm_need_key"])
        except ReaDesktopError as exc:
            return partial(request, "partials/flash.html", kind="err", text=exc.message)
        settings.vlm.enabled = enabled
        settings.vlm.base_url = base_url
        settings.vlm.model = model
        if f.get("media") in ("both", "video", "frames"):
            settings.vlm.media = f["media"]  # type: ignore[assignment]
        ctx.save_settings(settings)
        return hx_redirect(request, "/settings?msg=vlm_saved")

    @router.post("/settings/vlm/test")
    async def test_vlm(request: Request) -> Response:
        f = await form(request)
        key = (f.get("api_key") or "").strip() or vlm.get_api_key()
        if not key:
            return partial(request, "partials/flash.html", kind="err", text=strings()["vlm_need_key"])
        base_url, model = f.get("base_url") or "", (f.get("model") or "").strip()
        try:
            text = await asyncio.wait_for(
                asyncio.to_thread(vlm.check_connection, base_url, model, key), timeout=VLM_CHECK_LIMIT_S
            )
        except ReaDesktopError as exc:
            return partial(request, "partials/flash.html", kind="err", text=exc.message)
        except TimeoutError:
            return partial(request, "partials/flash.html", kind="err", text=strings()["vlm_test_timeout"])
        return partial(request, "partials/flash.html", kind="ok", text=text)

    @router.post("/settings/vlm/delete-key")
    async def delete_vlm_key(request: Request) -> Response:
        vlm.delete_api_key()
        settings = ctx.settings()
        settings.vlm.enabled = False
        ctx.save_settings(settings)
        return hx_redirect(request, "/settings?msg=key_deleted")

    @router.post("/settings/general")
    async def save_general(request: Request) -> Response:
        f = await form(request)
        settings = ctx.settings()
        if f.get("max_concurrent_jobs") in ("1", "2"):
            settings.max_concurrent_jobs = int(f["max_concurrent_jobs"])
        if f.get("ui_language") in LANGS:
            settings.ui_language = as_lang(f["ui_language"])
        ctx.save_settings(settings)
        return hx_redirect(request, "/settings?msg=general_saved")

    @router.post("/settings/updates")
    async def save_updates(request: Request) -> Response:
        f = await form(request)
        settings = ctx.settings()
        settings.updates.check = f.get("check") == "1"
        settings.updates.auto = f.get("auto") == "1"
        settings.updates.prerelease = f.get("prerelease") == "1"
        ctx.save_settings(settings)
        if settings.updates.check and ctx.updater is not None:
            ctx.updater.check_soon()  # e.g. test versions just turned on: show rc.N now, not tomorrow
        return hx_redirect(request, "/settings?msg=general_saved")

    # ---- Update (F10) -------------------------------------------------------------------------------

    def _busy_jobs() -> int:
        with ctx.store() as store:
            return sum(1 for j in store.list(limit=50) if not j.status.finished)

    def _update_view(request: Request, flash: tuple[str, str] | None = None) -> HTMLResponse:
        st = ctx.updater.snapshot() if ctx.updater is not None else None
        blocked = ctx.updater.blocked_reason(_busy_jobs()) if ctx.updater is not None else None
        rel = st.release if st is not None else None
        return partial(
            request,
            "partials/update_state.html",
            st=st,
            rel=rel,
            blocked=blocked,
            flash=flash,
            notes_html=MD.render(rel.notes) if rel is not None and rel.notes else "",
            releases_page=RELEASES_PAGE,
            version=st.current if st is not None else __version__,
        )

    @router.get("/update", response_class=HTMLResponse)
    async def update_page(request: Request) -> HTMLResponse:
        state = bytes(_update_view(request).body).decode("utf-8")
        return page(request, "update.html", "settings", state_html=state, s=ctx.settings())

    @router.get("/update/status", response_class=HTMLResponse)
    async def update_status(request: Request) -> Response:
        resp = _update_view(request)
        st = ctx.updater.snapshot() if ctx.updater is not None else None
        if st is None or st.status not in ("checking", "downloading"):
            resp.status_code = HTMX_STOP_POLLING
        return resp

    @router.post("/update/check", response_class=HTMLResponse)
    async def update_check(request: Request) -> Response:
        if ctx.updater is not None:
            await asyncio.to_thread(ctx.updater.check)
        return _update_view(request)

    @router.post("/update/download", response_class=HTMLResponse)
    async def update_download(request: Request) -> Response:
        if ctx.updater is not None:
            ctx.updater.start_download()
        return _update_view(request)

    @router.post("/update/install", response_class=HTMLResponse)
    async def update_install(request: Request) -> Response:
        if ctx.updater is None:
            return _update_view(request)
        if reason := ctx.updater.blocked_reason(_busy_jobs()):
            return _update_view(request, ("err", strings()[reason]))
        try:
            how = ctx.updater.install(relaunch=True)
        except UpdateError as exc:
            return _update_view(request, ("err", strings()[exc.key]))
        if how == "manual":
            return _update_view(request, ("ok", strings()["upd_mac_manual"]))
        if ctx.quit_app is not None:
            asyncio.get_running_loop().call_later(0.8, ctx.quit_app)
        return _update_view(request, ("ok", strings()["upd_installing"]))

    @router.post("/settings/rebuild-history")
    async def rebuild_history(request: Request) -> Response:
        with ctx.store() as store:
            n = store.rebuild_from_job_json()
        return hx_redirect(request, f"/settings?msg=rebuilt_{n}")

    @router.post("/settings/open-data")
    async def open_data(request: Request) -> Response:
        ctx.open_folder(ctx.paths.data)
        return Response(status_code=204)

    return router
