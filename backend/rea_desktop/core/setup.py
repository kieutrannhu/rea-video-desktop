"""First-run setup (F9, docs/04-ux.md S0): check ffmpeg, download the core's models one by one on a background
thread, report progress per item, retry on demand.

Downloads run in the window's process (the core's own functions, through adapters/models.py). An MCP server
started while models are missing is not blocked: the core still downloads lazily inside the analysis.
"""

from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from rea_desktop.adapters.models import ModelItem, model_items, present
from rea_desktop.core.errors import ReaDesktopError
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.proc import ffmpeg_dir

log = logging.getLogger(__name__)

Status = Literal["pending", "running", "done", "failed", "warning"]
POLL_S = 0.5


@dataclass(frozen=True)
class ItemState:
    key: str
    required: bool
    status: Status = "pending"
    done_bytes: int = 0
    total_bytes: int = 0
    message: str = ""

    @property
    def percent(self) -> int:
        if self.status in ("done", "warning"):
            return 100
        if not self.total_bytes:
            return 0
        return min(99, round(100 * self.done_bytes / self.total_bytes))


@dataclass(frozen=True)
class SetupSnapshot:
    items: tuple[ItemState, ...]
    running: bool
    dismissed: bool

    @property
    def ready(self) -> bool:
        """Every required item is done (optional ones may have failed: they only warn)."""
        return all(i.status == "done" for i in self.items if i.required)

    @property
    def percent(self) -> int:
        total = sum(i.total_bytes for i in self.items) or 1
        got = sum(
            i.total_bytes if i.status in ("done", "warning") else min(i.done_bytes, i.total_bytes)
            for i in self.items
        )
        return 100 if self.ready and not self.running else min(99, round(100 * got / total))

    @property
    def has_warnings(self) -> bool:
        return any(i.status == "warning" for i in self.items)

    @property
    def failed_required(self) -> bool:
        return any(i.required and i.status == "failed" for i in self.items)


def _friendly(exc: BaseException) -> str:
    text = str(exc)
    if "checksum" in text:
        return "File tải về không khớp mã kiểm tra (có thể nguồn đã đổi file). Thử lại sau."
    if isinstance(exc, OSError | TimeoutError) or "urlopen" in text or "timed out" in text:
        return "Không tải được. Kiểm tra kết nối mạng rồi bấm Thử lại."
    return "Có lỗi khi tải. Bấm Thử lại; nếu vẫn lỗi, xem chi tiết kỹ thuật trong log."


@dataclass
class ModelSetup:
    paths: AppPaths
    items_factory: Callable[[], Sequence[ModelItem]] = model_items
    ffmpeg_check: Callable[[], object] = ffmpeg_dir
    _states: dict[str, ItemState] = field(default_factory=dict)
    _items: list[ModelItem] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _thread: threading.Thread | None = None
    dismissed: bool = False

    def __post_init__(self) -> None:
        self._items = list(self.items_factory())
        self._states = {"ffmpeg": ItemState("ffmpeg", True)}
        for it in self._items:
            ok = present(self.paths.models_dir, it)
            self._states[it.key] = ItemState(
                it.key, it.required, "done" if ok else "pending", 0, it.approx_bytes
            )
        self._check_ffmpeg()

    # ---- reading --------------------------------------------------------------------------------------

    def snapshot(self) -> SetupSnapshot:
        with self._lock:
            return SetupSnapshot(tuple(self._states.values()), self.running, self.dismissed)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def needs_setup(self) -> bool:
        """Cheap: files exist + ffmpeg found. Optional models never force the setup screen."""
        return not self.snapshot().ready

    # ---- doing ----------------------------------------------------------------------------------------

    def _set(self, key: str, **changes: object) -> None:
        with self._lock:
            self._states[key] = replace(self._states[key], **changes)  # type: ignore[arg-type]

    def _check_ffmpeg(self) -> None:
        try:
            self.ffmpeg_check()
            self._set("ffmpeg", status="done", message="")
        except ReaDesktopError as exc:
            self._set("ffmpeg", status="failed", message=exc.message)

    def start(self) -> bool:
        """Start (or restart, for failed items) the downloads. False if already running."""
        with self._lock:
            if self.running:
                return False
            for key, st in self._states.items():
                if st.status in ("failed", "warning") and key != "ffmpeg":
                    self._states[key] = replace(st, status="pending", done_bytes=0, message="")
            self._thread = threading.Thread(target=self._run, name="model-setup", daemon=True)
            self._thread.start()
        return True

    def _run(self) -> None:
        os.environ["REA_VIDEO_MODELS"] = str(self.paths.models_dir)  # the core's download folder
        self.paths.models_dir.mkdir(parents=True, exist_ok=True)
        self._check_ffmpeg()
        for it in self._items:
            if self._states[it.key].status == "done":
                continue
            self._set(it.key, status="running", done_bytes=0, message="")
            stop = threading.Event()
            watcher = threading.Thread(target=self._watch_parts, args=(it.key, stop), daemon=True)
            watcher.start()
            try:
                it.ensure()
                self._set(it.key, status="done", done_bytes=it.approx_bytes, message="")
            except Exception as exc:  # one failed item must not stop the others
                log.warning("model %s: %s", it.key, exc)
                status: Status = "failed" if it.required else "warning"
                self._set(it.key, status=status, message=_friendly(exc))
            finally:
                stop.set()
                watcher.join(2)

    def _watch_parts(self, key: str, stop: threading.Event) -> None:
        """The core writes each download to '<name>.<pid>.<id>.part' in the models folder: its size is our progress."""
        while not stop.wait(POLL_S):
            size = 0
            for part in self.paths.models_dir.glob("*.part"):
                with contextlib.suppress(OSError):  # renamed away between glob and stat
                    size += part.stat().st_size
            if size:
                self._set(key, done_bytes=size)

    def dismiss(self) -> None:
        self.dismissed = True

    def wait(self, timeout: float | None = None) -> None:  # tests and CLI
        t = self._thread
        if t is not None:
            t.join(timeout)
        else:
            time.sleep(0)
