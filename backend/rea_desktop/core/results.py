"""Finished-job results for the Result screen and (later) the MCP tools. web/ and mcp/ call this, never adapters/."""

from __future__ import annotations

from pathlib import Path

from rea_desktop.adapters.result import read_result
from rea_desktop.core.models import ResultView


def load_result(job_dir: Path) -> ResultView:
    return read_result(job_dir)
