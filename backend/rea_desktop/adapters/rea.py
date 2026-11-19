"""Wrapper around the rea-video core: run an analysis, report progress, read the summary back.

The only module (with patches.py) that imports rea_video. rea_video is imported lazily so the window and
the MCP server start fast and do not load OpenCV / onnxruntime until a job actually runs.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

# Commit of vendor/rea-video; keep in sync with vendor/UPSTREAM.md.
CORE_COMMIT = "ac470773188574833b839be17abee6162201ddf9"

CORE_LOGGER = "rea_video"

ProgressFn = Callable[[float, str], None]


def core_info() -> dict[str, str]:
    import rea_video

    return {"package_version": rea_video.__version__, "commit": CORE_COMMIT[:7]}


class ProgressFromLog(logging.Handler):
    """Turns the core's INFO lines into (progress 0..1, stage). Stages match docs/04-ux.md S2.

    Ranges were set from a real run (19 s and 72 s sample videos): shot classification is the long part.
    """

    _SHOT = re.compile(r"^shot_(\d+) ")
    _DETECTED = re.compile(r"^detected (\d+) shots")
    _SURVEYED = re.compile(r"^survey: (\d+) shots")

    def __init__(self, report: ProgressFn) -> None:
        super().__init__(level=logging.INFO)
        self.report = report
        self.total_shots = 0

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = record.getMessage()
        except Exception:  # a malformed log call in the core must not break the job
            return
        if m := self._DETECTED.match(msg) or self._SURVEYED.match(msg):
            self.total_shots = int(m.group(1))
            self.report(0.12, "shots")
        elif msg.startswith("separating stems"):
            self.report(0.15, "stems")
        elif msg.startswith("packaging layer"):
            self.report(0.2, "text")
        elif m := self._SHOT.match(msg):
            done = int(m.group(1))
            frac = done / self.total_shots if self.total_shots else 0.5
            self.report(0.25 + 0.55 * min(frac, 1.0), "classify")
        elif msg.startswith(("separating speakers", "transcribing speech")):
            self.report(0.82, "speech")
        elif msg.startswith("rendered shots"):
            self.report(0.92, "report")
        elif msg.startswith("done in"):
            self.report(0.98, "report")


def run_analysis(
    video: Path,
    out_dir: Path,
    *,
    lang: str,
    use_vlm: bool,
    ocr: bool,
    asr: bool,
    on_progress: ProgressFn,
    log_file: Path | None = None,
) -> None:
    """Run rea_video's decompose into out_dir. Raises whatever the core raises."""
    from rea_video.pipeline import decompose

    from rea_desktop.adapters.patches import apply_patches

    apply_patches()
    core_log = logging.getLogger(CORE_LOGGER)
    core_log.setLevel(logging.INFO)
    progress = ProgressFromLog(on_progress)
    core_log.addHandler(progress)
    file_handler: logging.Handler | None = None
    if log_file is not None:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        core_log.addHandler(file_handler)
    try:
        on_progress(0.02, "starting")
        decompose(video, out_dir, use_vlm=use_vlm, ocr=ocr, asr=asr, lang=lang, memory=False)
    finally:
        core_log.removeHandler(progress)
        if file_handler is not None:
            core_log.removeHandler(file_handler)
            file_handler.close()


def read_summary(out_dir: Path) -> dict[str, Any]:
    """Pick the few fields the app stores from breakdown.json. Missing fields become None / empty."""
    b = json.loads((out_dir / "breakdown.json").read_text(encoding="utf-8"))
    summary = b.get("summary") or {}
    mix = {
        str(item.get("label")): round(float(item.get("ratio") or 0.0), 4)
        for item in summary.get("production_mix") or []
        if item.get("label")
    }
    vlm = ((b.get("analysis") or {}).get("vlm")) or {}
    return {
        "shot_count": int(summary.get("shots") or len(b.get("shots") or [])),
        "duration_s": summary.get("duration"),
        "made_summary": mix,
        "vlm_used": bool(vlm.get("used")),
    }
