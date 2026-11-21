"""Small file helpers shared by the app."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path


def write_text_atomic(path: Path, text: str) -> None:
    """Write via a temp file in the same folder, then rename over the target.

    Each writer gets its own temp name: the window, its worker, the MCP server and a review can all update
    the same job.json at once, and a shared "x.tmp" name made one writer rename the other's file away.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        _replace_with_retry(Path(tmp), path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _replace_with_retry(src: Path, dst: Path, attempts: int = 50, wait_s: float = 0.02) -> None:
    """Windows refuses to replace a file that another writer is replacing (or a reader has open) at that
    instant: PermissionError. It clears within milliseconds, so try again for up to about a second."""
    for i in range(attempts):
        try:
            src.replace(dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(wait_s)
