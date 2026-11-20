"""Fake model items for setup tests: they write files like the core does (a growing '*.part', then rename)."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from rea_desktop.adapters.models import ModelItem


def _download(name: str, size: int, chunks: int = 5, delay: float = 0.0, fail: BaseException | None = None):  # noqa: ANN202
    def ensure() -> Path:
        root = Path(os.environ["REA_VIDEO_MODELS"])
        part = root / f"{name}.{os.getpid()}.x.part"
        try:
            with part.open("wb") as f:
                for _ in range(chunks):
                    f.write(b"\0" * (size // chunks))
                    f.flush()
                    time.sleep(delay)
            if fail is not None:
                raise fail
            final = root / name
            part.replace(final)
            return final
        finally:
            part.unlink(missing_ok=True)

    return ensure


class Gate:
    """Lets a test hold a download open until it says so."""

    def __init__(self) -> None:
        self.release = threading.Event()

    def ensure_after_release(self, name: str, size: int):  # noqa: ANN201
        inner = _download(name, size)

        def ensure() -> Path:
            root = Path(os.environ["REA_VIDEO_MODELS"])
            with (root / f"{name}.held.part").open("wb") as f:
                f.write(b"\0" * (size // 2))
            self.release.wait(30)
            (root / f"{name}.held.part").unlink(missing_ok=True)
            return inner()

        return ensure


def items(
    *, fail_required: bool = False, fail_optional: bool = True, delay: float = 0.0, gate: Gate | None = None
):  # noqa: ANN201
    a = gate.ensure_after_release("a.onnx", 1000) if gate else _download("a.onnx", 1000, delay=delay)
    return lambda: [
        ModelItem("stems", True, 1000, ("a.onnx",), a),
        ModelItem(
            "effects",
            True,
            2000,
            ("b.onnx",),
            _download("b.onnx", 2000, fail=OSError("<urlopen error timed out>") if fail_required else None),
        ),
        ModelItem("speech", True, 500, ("c.onnx",), _download("c.onnx", 500)),
        ModelItem(
            "speakers",
            False,
            300,
            ("d.onnx",),
            _download("d.onnx", 300, fail=OSError("checksum mismatch for d.onnx") if fail_optional else None),
        ),
        ModelItem("faces", False, 100, ("e.onnx",), _download("e.onnx", 100)),
    ]
