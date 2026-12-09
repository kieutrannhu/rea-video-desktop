"""Image review through the core: an AI client looks at each shot and sends answers (labels, description,
per-shot prompts) back. Mirrors `rea-video review` and `rea-video apply-review` (vendor cli.py)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rea_desktop.adapters.corelock import with_core_lock


def _breakdown(out: Path) -> dict[str, Any]:
    return json.loads((out / "breakdown.json").read_text(encoding="utf-8"))


@with_core_lock
def build_review(out: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """(tasks, answer template) exactly as the core builds them."""
    from rea_video.i18n import set_lang
    from rea_video.review import build_tasks

    b = _breakdown(out)
    set_lang(b.get("lang") or "en")
    return build_tasks(b, str(out))


@with_core_lock
def apply_review(out: Path, answers: dict[str, Any], by: str) -> dict[str, Any]:
    """Merge answers into breakdown.json and rewrite every report (breakdown, VIDEO.md, report.html).

    Returns the core's log: applied shot ids, problems, unanswered shots, label changes.
    """
    from rea_video.i18n import set_lang
    from rea_video.pipeline import finalize
    from rea_video.review import apply_answers

    from rea_desktop.adapters.patches import apply_patches

    apply_patches()
    b = _breakdown(out)
    set_lang(b.get("lang") or "en")
    log = apply_answers(b, answers, by=by)
    b = finalize(b, out)
    before = log.get("before") or {}
    changed = [
        {"shot": r["id"], "from": before[r["id"]], "to": r["base"]["label"]}
        for r in b.get("shots") or []
        if r.get("id") in before and before[r["id"]] != (r.get("base") or {}).get("label")
    ]
    return {
        "applied": list(log.get("applied") or []),
        "problems": [str(p) for p in log.get("problems") or []],
        "unanswered": list(log.get("unanswered") or []),
        "changed": changed,
        "verdict": (b.get("summary") or {}).get("verdict"),
    }


def known_labels() -> list[str]:
    """Production labels the core accepts in label_probs."""
    from rea_video.classify import LABELS

    return list(LABELS)
