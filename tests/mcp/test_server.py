"""MCP tools called in-process (no core run): bookkeeping, reading, errors, images."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from PIL import Image

from rea_desktop.core import review as review_core
from rea_desktop.core.connect import last_seen
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary
from rea_desktop.core.paths import AppPaths
from rea_desktop.mcp.server import build_server
from tests.web.test_result import make_output


def call(server: MCPServer, tool_name: str, **args: Any) -> Any:
    result = asyncio.run(server.call_tool(tool_name, args))
    return result


def as_json(result: Any) -> Any:
    return json.loads(result.content[0].text)


@pytest.fixture
def server(tmp_paths: AppPaths) -> MCPServer:
    return build_server(lambda: tmp_paths)


@pytest.fixture
def done_job(tmp_paths: AppPaths, video: Path) -> str:
    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    out = s.job_dir(job.id)
    make_output(out, with_prompt=False)
    # a real-size key-frame sheet so get_shot has something to shrink
    Image.new("RGB", (2400, 1350), (40, 120, 200)).save(out / "shots" / "shot_001.jpg")
    (out / "VIDEO.md").write_text("# VIDEO.md\nmap: video/timeline.md\n", encoding="utf-8")
    (out / "video" / "timeline.md").write_text("| shot | made |\n", encoding="utf-8")
    s.finish_done(job.id, AnalysisSummary(shot_count=2, made_summary={"live_action": 1.0}, vlm_used=False))
    s.close()
    return job.id


def test_tools_are_listed(server: MCPServer) -> None:
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert {
        "analyze_video",
        "wait_job",
        "get_overview",
        "get_shot",
        "get_review_tasks",
        "submit_review",
    } <= names


def test_analyze_creates_job_and_dedupes(server: MCPServer, video: Path, tmp_paths: AppPaths) -> None:
    first = as_json(call(server, "analyze_video", path=str(video)))
    assert first["created"] is True and first["status"] == "queued"
    again = as_json(call(server, "analyze_video", path=str(video)))
    # an AI retrying the call while the first is still queued gets the same job, not a second analysis
    assert again["created"] is False and again["job_id"] == first["job_id"]
    jobs = as_json(call(server, "list_jobs"))["jobs"]
    assert len(jobs) == 1 and last_seen(tmp_paths.data)
    with pytest.raises(ToolError, match="not a full path"):
        call(server, "analyze_video", path="clip.mp4")


def test_finished_video_is_reused_unless_forced(server: MCPServer, video: Path, done_job: str) -> None:
    got = as_json(call(server, "analyze_video", path=str(video)))
    assert got["created"] is False and got["job_id"] == done_job and "force=true" in got["note"]
    forced = as_json(call(server, "analyze_video", path=str(video), force=True))
    assert forced["created"] is True and forced["job_id"] != done_job


def test_errors_are_readable_tool_errors(server: MCPServer, tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="Không tìm thấy file video"):
        call(server, "analyze_video", path=str(tmp_path / "không có.mp4"))
    with pytest.raises(ToolError, match="job_not_found"):
        call(server, "get_job", job_id="nope")
    with pytest.raises(ToolError, match="VLM is not configured"):
        call(server, "analyze_video", path=str(tmp_path), use_vlm=True)


def test_wait_job_returns_on_timeout(server: MCPServer, video: Path) -> None:
    job = as_json(call(server, "analyze_video", path=str(video)))
    got = as_json(call(server, "wait_job", job_id=job["job_id"], timeout_s=1))
    assert got["status"] == "queued"


def test_reading_tools_on_unfinished_job_are_refused(server: MCPServer, video: Path) -> None:
    job = as_json(call(server, "analyze_video", path=str(video)))
    with pytest.raises(ToolError, match="chưa phân tích xong"):
        call(server, "get_overview", job_id=job["job_id"])


def test_overview_section_and_whitelist(server: MCPServer, done_job: str) -> None:
    assert call(server, "get_overview", job_id=done_job).content[0].text.startswith("# VIDEO.md")
    assert "| shot | made |" in call(server, "get_section", job_id=done_job, name="timeline").content[0].text
    for bad in ("../VIDEO", "breakdown", "timeline.md", "TIMELINE"):
        with pytest.raises(ToolError, match="section_not_found"):
            call(server, "get_section", job_id=done_job, name=bad)


def test_get_shot_returns_text_and_small_image(server: MCPServer, done_job: str) -> None:
    result = call(server, "get_shot", job_id=done_job, shot=1)
    kinds = [type(c).__name__ for c in result.content]
    assert kinds == ["TextContent", "ImageContent"]
    assert "shot: 1" in result.content[0].text
    import base64
    import io

    img = Image.open(io.BytesIO(base64.b64decode(result.content[1].data)))
    assert max(img.size) <= 1024 and img.format == "JPEG"
    with pytest.raises(ToolError, match="Không có cảnh 9"):
        call(server, "get_shot", job_id=done_job, shot=9)


def test_review_tools_validate_and_merge_batches(
    server: MCPServer, done_job: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    template = {
        "shots": [{"id": "shot_001", "replication": {}}, {"id": "shot_002", "replication": {}}],
        "story": {},
    }
    tasks = {
        "instructions": "look",
        "video_context": {},
        "shots": [
            {"id": "shot_001", "index": 1, "priority": "high", "tool": {"label": "live_action"}},
            {"id": "shot_002", "index": 2, "priority": "low", "tool": {}},
        ],
    }
    applied: list[dict[str, Any]] = []
    monkeypatch.setattr(review_core, "build_review", lambda out: (tasks, template))
    monkeypatch.setattr(review_core, "known_labels", lambda: ["live_action", "ai_video"])
    monkeypatch.setattr(
        review_core,
        "apply_review",
        lambda out, answers, by: (
            applied.append(answers)
            or {
                "applied": [a["id"] for a in answers["shots"] if a.get("replication")],
                "problems": [],
                "unanswered": [],
                "changed": [],
                "verdict": "v",
            }
        ),
    )
    monkeypatch.setattr(
        review_core,
        "read_summary",
        lambda out: {"shot_count": 2, "made_summary": {"ai_video": 1.0}, "vlm_used": False},
    )

    page = as_json(call(server, "get_review_tasks", job_id=done_job, shots="2"))
    assert [t["shot"] for t in page["tasks"]] == [2] and "instructions" not in page
    first = as_json(call(server, "get_review_tasks", job_id=done_job, shots="1-2"))
    assert first["instructions"] == "look" and "story" in first["answer_template"]

    with pytest.raises(ToolError, match="shot_099"):
        call(server, "submit_review", job_id=done_job, answers={"shots": [{"id": "shot_099"}]})
    with pytest.raises(ToolError, match="replication phải là object"):
        call(
            server,
            "submit_review",
            job_id=done_job,
            answers={"shots": [{"id": "shot_001", "replication": "x"}]},
        )
    with pytest.raises(ToolError, match="Trường không hợp lệ"):
        call(server, "submit_review", job_id=done_job, answers={"oops": 1})

    with pytest.raises(ToolError, match="thiếu label_probs"):
        call(
            server,
            "submit_review",
            job_id=done_job,
            answers={"shots": [{"id": "shot_001", "replication": {"video_prompt_en": "x"}}]},
        )
    with pytest.raises(ToolError, match="nhãn không hợp lệ"):
        call(
            server,
            "submit_review",
            job_id=done_job,
            answers={"shots": [{"id": "shot_001", "label_probs": {"cartoon": 1}}]},
        )
    with pytest.raises(ToolError, match="không âm"):
        call(
            server,
            "submit_review",
            job_id=done_job,
            answers={"shots": [{"id": "shot_001", "label_probs": {"ai_video": 0}}]},
        )

    p1 = {"id": "shot_001", "label_probs": {"live_action": 1}, "replication": {"video_prompt_en": "one"}}
    p2 = {
        "id": "shot_002",
        "label_probs": {"ai_video": 0.9, "live_action": 0.1},
        "replication": {"video_prompt_en": "two"},
    }
    call(server, "submit_review", job_id=done_job, answers={"shots": [p1]})
    got = as_json(call(server, "submit_review", job_id=done_job, answers={"shots": [p2]}, reviewer="claude"))
    assert [a["replication"] for a in applied[-1]["shots"]] == [
        p1["replication"],
        p2["replication"],
    ]  # batches merged
    assert got["reviewed_by"] == "claude" and got["applied_total"] == ["shot_001", "shot_002"]
    assert as_json(call(server, "get_job", job_id=done_job))["reviewed_by"] == "claude"


def test_review_refuses_while_another_review_writes(
    server: MCPServer, done_job: str, tmp_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(review_core, "build_review", lambda out: ({}, {"shots": [{"id": "shot_001"}]}))
    (tmp_paths.jobs_dir / done_job / review_core.LOCK_FILE).write_text("", encoding="utf-8")
    with pytest.raises(ToolError, match="review_busy"):
        call(server, "submit_review", job_id=done_job, answers={"shots": []})


def test_shot_range_parser() -> None:
    assert review_core.parse_shot_range("1-3, 7,5", 10) == [1, 2, 3, 5, 7]
    assert review_core.parse_shot_range("8-12", 10) == [8, 9, 10]
    assert review_core.parse_shot_range(None, 3) == [1, 2, 3]
    with pytest.raises(review_core.ReviewError):
        review_core.parse_shot_range("a-b", 3)
