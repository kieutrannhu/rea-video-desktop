"""Layered reading of a finished job for AI clients (VIDEO.md first, details on request), with images
shrunk for vision models. Only files inside the job's video/ folder and its own key frames are readable."""

from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image

from rea_desktop.core.errors import InvalidJobStateError, ReaDesktopError
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import JobStatus
from rea_desktop.core.results import load_result

MAX_TEXT_CHARS = 40_000
MAX_IMAGE_SIDE = 1024
JPEG_QUALITY = 80
_SECTION_NAME = re.compile(r"^[a-z][a-z_]{0,30}$")


class SectionNotFoundError(ReaDesktopError):
    code = "section_not_found"


def _done_dir(store: JobStore, job_id: str) -> Path:
    job = store.get(job_id)
    if job.status is not JobStatus.DONE:
        raise InvalidJobStateError(f"Job chưa phân tích xong (trạng thái: {job.status.value}).")
    return store.job_dir(job_id)


def _clip(text: str, what: str) -> str:
    if len(text) <= MAX_TEXT_CHARS:
        return text
    return text[:MAX_TEXT_CHARS] + f"\n\n[… cut at {MAX_TEXT_CHARS} characters of {len(text)} in {what}]"


def available_sections(store: JobStore, job_id: str) -> list[str]:
    folder = _done_dir(store, job_id) / "video"
    return sorted(p.stem for p in folder.glob("*.md"))


def overview(store: JobStore, job_id: str) -> str:
    path = _done_dir(store, job_id) / "VIDEO.md"
    if not path.is_file():
        raise SectionNotFoundError("Không có VIDEO.md cho video này.")
    return _clip(path.read_text(encoding="utf-8"), "VIDEO.md")


def section(store: JobStore, job_id: str, name: str) -> str:
    names = available_sections(store, job_id)
    if not _SECTION_NAME.match(name) or name not in names:
        raise SectionNotFoundError(f"Không có phần '{name}'. Các phần có: {', '.join(names)}.")
    path = store.job_dir(job_id) / "video" / f"{name}.md"
    return _clip(path.read_text(encoding="utf-8"), f"video/{name}.md")


def shrink_jpeg(path: Path, max_side: int = MAX_IMAGE_SIDE) -> bytes:
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return buf.getvalue()


def shot_detail(store: JobStore, job_id: str, shot: int) -> tuple[str, bytes | None]:
    """(text of video/shots/NN.md, key-frame sheet as a small JPEG or None)."""
    out = _done_dir(store, job_id)
    shots = load_result(out).shots
    match = next((s for s in shots if s.index == shot), None)
    if match is None:
        raise SectionNotFoundError(f"Không có cảnh {shot}. Video này có {len(shots)} cảnh (1–{len(shots)}).")
    text_path = out / "video" / "shots" / f"{shot:02d}.md"
    text = text_path.read_text(encoding="utf-8") if text_path.is_file() else ""
    image_rel = match.sheet or match.thumb
    image = shrink_jpeg(out / image_rel) if image_rel else None
    return _clip(text, text_path.name), image
