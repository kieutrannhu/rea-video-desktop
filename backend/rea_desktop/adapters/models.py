"""The core's model downloads, one entry per group, for the first-run setup screen (F9).

Each `ensure` is the core's own function: same URL, same SHA-256 check, same temp-file-then-rename. The core
reports no progress, but every download goes to a `*.part` file in the models folder, which the setup
watches. `files` lists what must exist for a quick "already there?" check without hashing 450 MB.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from rea_desktop.adapters.patches import speaker_models_for_setup


@dataclass(frozen=True)
class ModelItem:
    key: str
    required: bool  # optional items (faces, speakers) only produce a warning when they fail
    approx_bytes: int
    files: tuple[str, ...]
    ensure: Callable[[], object]


def _faces() -> object:
    from rea_video import faces

    got = faces._ensure_model()  # returns None when the download failed (the core then falls back)
    if got is None:
        raise OSError("face model download failed")
    return got


def model_items() -> list[ModelItem]:
    from rea_video import effects, faces, speakers, speech, stems

    return [
        ModelItem("stems", True, 66_759_214, (stems.MODEL_NAME,), stems.ensure_model),
        ModelItem("effects", True, 149_188_142, (effects.MODEL_NAME,), effects.ensure_model),
        ModelItem(
            "speech",
            True,
            165_000_000,  # archive size is not published; ~160 MB per the core
            (speech.VAD_NAME, *(f"{speech.MODEL_DIR}/{f}" for f in speech.MODEL_FILES)),
            speech.ensure_models,
        ),
        ModelItem(
            "speakers",
            False,
            35_000_000,
            (f"{speakers.SEG_DIR}/{speakers.SEG_FILE}", speakers.EMB_NAME),
            speaker_models_for_setup,  # records / clears the "known bad" marker the analyses read
        ),
        ModelItem("faces", False, 232_589, (faces.MODEL_NAME,), _faces),
    ]


def present(models_dir: Path, item: ModelItem) -> bool:
    return all((models_dir / f).is_file() for f in item.files)
