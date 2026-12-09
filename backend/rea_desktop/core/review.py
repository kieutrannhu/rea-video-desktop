"""Image review by an AI client (Claude / Codex through MCP): hand out tasks, take answers back.

Answers can arrive in several batches (big videos have 60+ shots). Every batch is merged by shot id into
review_answers.json in the job folder, and the whole set is applied again, so the result always reflects
all answers so far. A lock file stops two reviews from rewriting the same job at once.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from rea_desktop.adapters.rea import read_summary
from rea_desktop.adapters.review import apply_review, build_review, known_labels
from rea_desktop.core.errors import InvalidJobStateError, ReaDesktopError
from rea_desktop.core.fileio import write_text_atomic
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary, JobStatus

ANSWERS_FILE = "review_answers.json"
LOCK_FILE = "review.lock"
LOCK_STALE_S = 600
TOP_LEVEL_KEYS = ("aspects", "story", "cast", "packaging")
HINT_CHARS = 300
TASKS_PAGE = 15  # shots per get_review_tasks reply when no range is given


class ReviewError(ReaDesktopError):
    code = "invalid_review"


class ReviewBusyError(ReaDesktopError):
    code = "review_busy"


def parse_shot_range(spec: str | None, total: int) -> list[int]:
    """'1-10,15' -> [1..10, 15]; None or '' -> all shots."""
    if not spec:
        return list(range(1, total + 1))
    picked: set[int] = set()
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        try:
            if "-" in part:
                a, b = (int(x) for x in part.split("-", 1))
                # clip before building the range: '1-999999999' must not allocate a billion numbers
                picked.update(range(max(1, min(a, b)), min(total, max(a, b)) + 1))
            else:
                picked.add(int(part))
        except ValueError as exc:
            raise ReviewError(f"Không hiểu dải cảnh '{spec}'. Ví dụ đúng: '1-10' hoặc '3,5,8'.") from exc
    return sorted(n for n in picked if 1 <= n <= total)


def _done_job_dir(store: JobStore, job_id: str) -> Path:
    job = store.get(job_id)
    if job.status is not JobStatus.DONE:
        raise InvalidJobStateError(
            f"Job chưa phân tích xong (trạng thái: {job.status.value}). Hãy chờ job xong."
        )
    return store.job_dir(job_id)


def _compact_task(task: dict[str, Any]) -> dict[str, Any]:
    tool = task.get("tool") or {}
    hints = str(task.get("hints") or "")
    return {
        "shot": task.get("index"),
        "id": task.get("id"),
        "time": [task.get("start"), task.get("end")],
        "priority": task.get("priority"),
        "why": task.get("why") or [],
        "tool_guess": {
            "label": tool.get("label"),
            "confidence": tool.get("confidence"),
            "second": tool.get("second"),
            "evidence": tool.get("evidence") or [],
        },
        "hints": hints[:HINT_CHARS] + ("…" if len(hints) > HINT_CHARS else ""),
    }


def review_tasks(
    store: JobStore, job_id: str, shots: str | None = None, only_high: bool = False
) -> dict[str, Any]:
    out = _done_job_dir(store, job_id)
    tasks, template = build_review(out)
    all_tasks = tasks.get("shots") or []
    paged = not shots and len(all_tasks) > TASKS_PAGE
    if paged:  # keep one reply small enough for the AI client (Claude Code stops at ~25k tokens)
        shots = f"1-{TASKS_PAGE}"
    wanted = set(parse_shot_range(shots, len(all_tasks)))
    picked = [
        t for t in all_tasks if t.get("index") in wanted and (not only_high or t.get("priority") == "high")
    ]
    ids = {t.get("id") for t in picked}
    first_page = 1 in wanted
    result: dict[str, Any] = {
        "job_id": job_id,
        "total_shots": len(all_tasks),
        "high_priority_shots": [t.get("index") for t in all_tasks if t.get("priority") == "high"],
        "how_to_answer": (
            "Call get_shot(job_id, shot) to see each shot's key frames, then fill the matching entries of "
            "answer_template and send them with submit_review. Every shot you answer needs label_probs: "
            'your own judgment of how the shot was made, from what you see (e.g. {"live_action": 0.8, '
            '"ai_video": 0.2}); the core ignores answers without it. Write replication.video_prompt_en '
            "(and image_prompt when a first frame is needed): these are the per-shot prompts the user copies. "
            "Batches are fine: answers are merged by shot id."
        ),
        "allowed_labels": known_labels(),
        "tasks": [_compact_task(t) for t in picked],
        "answer_template": {"shots": [a for a in template.get("shots") or [] if a.get("id") in ids]},
    }
    if paged:
        result["next"] = (
            f"Only shots 1-{TASKS_PAGE} of {len(all_tasks)} are listed. Ask for the rest in batches, e.g. "
            f'get_review_tasks(job_id, shots="{TASKS_PAGE + 1}-{min(len(all_tasks), 2 * TASKS_PAGE)}").'
        )
    if first_page:
        result["instructions"] = tasks.get("instructions")
        result["video_context"] = tasks.get("video_context")
        result["answer_template"].update({k: template[k] for k in TOP_LEVEL_KEYS if k in template})
    return result


def _validate(answers: Any, template: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(answers, dict):
        raise ReviewError('answers phải là một object JSON, ví dụ {"shots": [{"id": "shot_001", ...}]}.')
    unknown_keys = set(answers) - {"shots", *TOP_LEVEL_KEYS, "by"}
    if unknown_keys:
        raise ReviewError(
            f"Trường không hợp lệ: {sorted(unknown_keys)}. Chỉ dùng: shots, {', '.join(TOP_LEVEL_KEYS)}."
        )
    shots = answers.get("shots") or []
    if not isinstance(shots, list) or not all(isinstance(s, dict) for s in shots):
        raise ReviewError("answers.shots phải là một danh sách object.")
    known = {a.get("id") for a in template.get("shots") or []}
    labels = known_labels()
    bad = [s.get("id") for s in shots if not isinstance(s.get("id"), str) or s.get("id") not in known]
    if bad:
        raise ReviewError(
            f"Không có cảnh nào mang id {bad}. Dùng id trong answer_template (ví dụ 'shot_001')."
        )
    for s in shots:
        rep = s.get("replication")
        if rep is not None and not isinstance(rep, dict):
            raise ReviewError(f"{s.get('id')}: replication phải là object.")
        if isinstance(rep, dict) and not all(isinstance(v, str) for v in rep.values()):
            raise ReviewError(f"{s.get('id')}: các prompt trong replication phải là chuỗi.")
        probs = s.get("label_probs")
        if not isinstance(probs, dict) or not probs:
            raise ReviewError(
                f"{s.get('id')}: thiếu label_probs. Mỗi cảnh trả lời cần đánh giá của bạn về cách làm cảnh "
                f'(ví dụ {{"live_action": 0.8, "ai_video": 0.2}}); lõi bỏ qua câu trả lời không có nó. '
                f"Nhãn hợp lệ: {', '.join(labels)}."
            )
        bad_labels = [k for k in probs if k not in labels]
        if bad_labels:
            raise ReviewError(
                f"{s.get('id')}: nhãn không hợp lệ {bad_labels}. Nhãn hợp lệ: {', '.join(labels)}."
            )
        values = list(probs.values())
        if (
            not all(isinstance(v, int | float) and not isinstance(v, bool) for v in values)
            or not all(math.isfinite(v) and v >= 0 for v in values)
            or not 0 < sum(values) < math.inf
        ):
            raise ReviewError(f"{s.get('id')}: label_probs phải là các số không âm, tổng lớn hơn 0.")
    return answers


@contextmanager
def _review_lock(out: Path) -> Iterator[None]:
    lock = out / LOCK_FILE
    with contextlib.suppress(FileNotFoundError):  # removed by its owner between the two calls
        if time.time() - lock.stat().st_mtime > LOCK_STALE_S:
            lock.unlink(missing_ok=True)  # left over by a crashed review
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise ReviewBusyError("Đang có một lượt soát khác ghi vào video này. Thử lại sau ít giây.") from exc
    os.close(fd)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def _merge(previous: dict[str, Any], batch: dict[str, Any], template: dict[str, Any]) -> dict[str, Any]:
    by_id = {a["id"]: a for a in template.get("shots") or []}
    by_id.update({a["id"]: a for a in previous.get("shots") or [] if a.get("id") in by_id})
    by_id.update({a["id"]: a for a in batch.get("shots") or []})
    merged: dict[str, Any] = {"shots": [by_id[a["id"]] for a in template.get("shots") or []]}
    for k in TOP_LEVEL_KEYS:
        if k in batch:
            merged[k] = batch[k]
        elif k in previous:
            merged[k] = previous[k]
        elif k in template:
            merged[k] = template[k]
    return merged


def submit_review(store: JobStore, job_id: str, answers: Any, reviewer: str) -> dict[str, Any]:
    out = _done_job_dir(store, job_id)
    reviewer = (reviewer or "ai").strip()[:40] or "ai"
    with _review_lock(out):
        _, template = build_review(out)
        batch = _validate(answers, template)
        saved = out / ANSWERS_FILE
        try:
            previous = json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else {}
        except ValueError:  # damaged by a crash: start over from this batch rather than failing every time
            previous = {}
        if not isinstance(previous, dict):
            previous = {}
        merged = _merge(previous, batch, template)
        merged["by"] = reviewer
        log = apply_review(out, merged, by=reviewer)
        write_text_atomic(saved, json.dumps(merged, ensure_ascii=False, indent=1))
        job = store.mark_reviewed(job_id, reviewer, AnalysisSummary.model_validate(read_summary(out)))
    from rea_desktop.core.results import load_result

    shots = load_result(out).shots
    return {
        "job_id": job_id,
        "reviewed_by": job.reviewed_by,
        "applied_in_this_batch": [s.get("id") for s in batch.get("shots") or []],
        "applied_total": log["applied"],
        "label_changes": log["changed"],
        "problems": log["problems"],
        "shots_with_prompt": sum(1 for s in shots if s.prompt),
        "total_shots": len(shots),
        "verdict": log["verdict"],
    }
