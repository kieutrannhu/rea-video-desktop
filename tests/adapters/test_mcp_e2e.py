"""End to end over stdio, the way Claude Desktop talks to us: start `rea-desktop mcp`, analyze a real
video with the real core (the window is closed: the MCP process runs the job itself), read results,
look at a shot image, send a review with per-shot prompts, check the app sees them. Slow (~2 min)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from rea_desktop.core.jobs import JobStore
from rea_desktop.core.paths import AppPaths, app_paths
from rea_desktop.core.results import load_result
from tests.conftest import SAMPLE_VIDEOS

pytestmark = pytest.mark.slow


def _exe() -> str:
    """The dev install by default; REA_DESKTOP_TEST_EXE points it at a packaged app (…/MacOS/rea-desktop, or rea-desktop-cli.exe on Windows)."""
    name = "rea-desktop.exe" if sys.platform == "win32" else "rea-desktop"
    script = Path(os.environ.get("REA_DESKTOP_TEST_EXE") or Path(sys.executable).with_name(name))
    assert script.is_file(), script
    return str(script)


async def _flow(data_dir: Path) -> dict[str, Any]:
    env = {**os.environ, "REA_DESKTOP_DATA_DIR": str(data_dir)}
    params = StdioServerParameters(command=_exe(), args=["mcp"], env=env)
    report: dict[str, Any] = {}
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        init = await s.initialize()
        report["instructions"] = init.instructions or ""

        async def call(tool_name: str, **args: Any) -> Any:
            res = await s.call_tool(tool_name, args)
            assert not res.is_error, f"{tool_name}: {res.content}"
            return res

        def j(res: Any) -> Any:
            return json.loads(res.content[0].text)

        job = j(await call("analyze_video", path=str(SAMPLE_VIDEOS / "dual_role.mp4")))
        report["created"] = job["created"]
        for _ in range(10):  # up to ~9 minutes
            job = j(await call("wait_job", job_id=job["job_id"], timeout_s=55))
            if job["status"] in ("done", "failed", "cancelled"):
                break
        report["job"] = job
        assert job["status"] == "done", job
        jid = job["job_id"]
        report["overview"] = (await call("get_overview", job_id=jid)).content[0].text
        report["timeline"] = (await call("get_section", job_id=jid, name="timeline")).content[0].text
        tasks = j(await call("get_review_tasks", job_id=jid))
        report["tasks"] = len(tasks["tasks"])
        shot = await call("get_shot", job_id=jid, shot=2)
        report["shot_content"] = [c.type for c in shot.content]
        guess = {t["id"]: t["tool_guess"]["label"] for t in tasks["tasks"]}
        answers = {
            "shots": [
                {
                    "id": a["id"],
                    "label_probs": {
                        guess[a["id"]]: 0.7,
                        "ai_video" if guess[a["id"]] != "ai_video" else "live_action": 0.3,
                    },
                    "replication": {
                        **a.get("replication", {}),
                        "video_prompt_en": f"Test prompt for {a['id']}",
                    },
                }
                for a in tasks["answer_template"]["shots"]
            ]
        }
        report["review"] = j(await call("submit_review", job_id=jid, answers=answers, reviewer="claude"))
        report["jid"] = jid
    return report


def test_full_flow_over_stdio(tmp_path: Path) -> None:
    data = tmp_path / "dữ liệu"
    # reuse the downloaded models: only the data folder is temporary (REA_DESKTOP_DATA_DIR)
    report = asyncio.run(_flow(data))
    assert "get_review_tasks" in report["instructions"]
    assert report["created"] is True
    assert report["job"]["shots"] >= 5
    assert report["overview"].lstrip().startswith("---") and "timeline" in report["timeline"].lower()
    assert report["tasks"] == report["job"]["shots"]
    assert report["shot_content"] == ["text", "image"]
    assert report["review"]["shots_with_prompt"] == report["job"]["shots"]
    paths = AppPaths(data=data, cache=app_paths().cache, config=app_paths().config, logs=app_paths().logs)
    store = JobStore(paths)
    job = store.get(report["jid"])
    assert job.reviewed_by == "claude"
    shots = load_result(store.job_dir(job.id)).shots
    assert all(s.prompt and s.prompt.startswith("Test prompt for shot_") for s in shots)
    store.close()
    shutil.rmtree(data, ignore_errors=True)
