"""Result screen against a small, hand-made rea-video output folder (same layout as the real core)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from rea_desktop.adapters.result import read_result
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.models import AnalysisSummary
from rea_desktop.core.paths import AppPaths
from rea_desktop.web.app import create_app
from rea_desktop.web.context import WebContext
from tests.web.conftest import HX, TOKEN

SHOT_MD = """---
videomd: 1
part: shot
shot: {n}
time:
- {a}
- {b}
inferred:
  made: {made}
  p: {p}
flags: {flags}
frames:
  sheet: shots/shot_{n:03d}.jpg
---

# Shot {n}
"""


def make_output(out: Path, *, with_prompt: bool) -> None:
    (out / "video" / "shots").mkdir(parents=True)
    (out / "shots").mkdir()
    (out / "stems").mkdir()
    (out / "packaging").mkdir()
    shots: list[dict[str, Any]] = []
    for n, made, p, low in [(1, "live_action", 0.91, False), (2, "ai_video", 0.55, True)]:
        (out / "video" / "shots" / f"{n:02d}.md").write_text(
            SHOT_MD.format(
                n=n, a=n - 1.0, b=float(n), made=made, p=p, flags='["low_confidence"]' if low else "[]"
            ),
            encoding="utf-8",
        )
        (out / "shots" / f"shot_{n:03d}_first.jpg").write_bytes(b"\xff\xd8jpeg")
        rec: dict[str, Any] = {"verdict": made}
        if with_prompt:
            rec["vlm"] = {"description": f'Close-up shot {n}, "quoted" <b>text</b>'}
        shots.append(rec)
    breakdown = {
        "lang": "en",
        "shots": shots,
        "audio": {"tempo_bpm": 118.2, "voice": {"present": True}, "music": {"present": False}},
        "speech": {"lines": [{"start": 0.1, "end": 1.9, "text": "Ép một ly <script>x</script>"}]},
    }
    (out / "breakdown.json").write_text(json.dumps(breakdown), encoding="utf-8")
    (out / "stems" / "vocals.wav").write_bytes(b"RIFF0000WAVE")
    (out / "packaging" / "subtitles.srt").write_text(
        "1\n00:00:00,000 --> 00:00:01,000\nxin chào\n", encoding="utf-8"
    )
    (out / "report.html").write_text(
        "<html><body>report<script>alert(1)</script></body></html>", encoding="utf-8"
    )
    (out / "video" / "remake.md").write_text(
        "---\npart: remake\n---\n\n## Remake plan\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n<script>alert('x')</script>\n",
        encoding="utf-8",
    )


@pytest.fixture
def done_job(tmp_paths: AppPaths, video: Path) -> str:
    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    make_output(s.job_dir(job.id), with_prompt=False)
    s.finish_done(
        job.id,
        AnalysisSummary(shot_count=2, made_summary={"live_action": 0.5, "ai_video": 0.5}, vlm_used=False),
    )
    s.close()
    return job.id


def test_adapter_reads_shots_audio_speech(tmp_path: Path) -> None:
    make_output(tmp_path, with_prompt=True)
    r = read_result(tmp_path)
    assert [s.index for s in r.shots] == [1, 2]
    assert r.shots[1].low_confidence and r.shots[1].made == "ai_video" and r.shots[1].p == 0.55
    assert r.shots[0].thumb == "shots/shot_001_first.jpg"
    assert r.shots[0].prompt and r.shots[0].prompt.startswith("Close-up shot 1")
    assert r.audio_files == {"vocals": "stems/vocals.wav"} and r.bpm == 118.2
    assert r.voice_present is True and r.music_present is False
    assert r.subtitles_file == "packaging/subtitles.srt" and len(r.speech) == 1
    assert r.remake_md and r.remake_md.startswith("## Remake plan") and r.has_report


def test_adapter_tolerates_empty_folder(tmp_path: Path) -> None:
    r = read_result(tmp_path)
    assert r.shots == [] and r.audio_files == {} and r.remake_md is None and not r.has_report


def test_result_page_shots_tab_default_and_claude_command(client: TestClient, done_job: str) -> None:
    page = client.get(f"/jobs/{done_job}").text
    assert 'class="tab on" role="tab" data-tab="t-shots"' in page
    assert page.count('class="shot"') == 2
    assert "⚠ Cần soát lại (1)" in page and "Quay thật 91%" in page
    assert "Prompt từng cảnh chưa có" in page and f"(job {done_job})" in page
    assert f"/jobs/{done_job}/files/shots/shot_001_first.jpg" in page


def test_result_page_with_prompts_escapes_them(client: TestClient, tmp_paths: AppPaths, video: Path) -> None:
    s = JobStore(tmp_paths)
    job, _ = s.create(video)
    s.claim_next(pid=1, max_running=1)
    make_output(s.job_dir(job.id), with_prompt=True)
    s.finish_done(job.id, AnalysisSummary(shot_count=2, made_summary={"ai_video": 1.0}, vlm_used=True))
    s.close()
    page = client.get(f"/jobs/{job.id}").text
    assert "Prompt từng cảnh chưa có" not in page
    assert "Sao chép prompt" in page and "<b>text</b>" not in page and "&lt;b&gt;text&lt;/b&gt;" in page


def test_audio_text_and_remake_tabs_escape_video_text(client: TestClient, done_job: str) -> None:
    page = client.get(f"/jobs/{done_job}").text
    assert f'src="/jobs/{done_job}/files/stems/vocals.wav"' in page
    assert "118 BPM" in page and "Tải về" in page  # no native save dialog in tests
    assert "<script>x</script>" not in page and "Ép một ly &lt;script&gt;" in page
    assert "<table>" in page and "<script>alert('x')</script>" not in page  # markdown, raw HTML disabled


def test_report_iframe_is_sandboxed_without_scripts(client: TestClient, done_job: str) -> None:
    page = client.get(f"/jobs/{done_job}").text
    assert 'sandbox="allow-same-origin"' in page and "allow-scripts" not in page


def test_job_files_are_served_and_traversal_blocked(
    client: TestClient, done_job: str, tmp_paths: AppPaths
) -> None:
    assert (
        client.get(f"/jobs/{done_job}/files/packaging/subtitles.srt")
        .text.replace("\r\n", "\n")
        .startswith("1\n")
    )
    (tmp_paths.data / "secret.txt").write_text("secret", encoding="utf-8")
    for bad in ("../../secret.txt", "..%2F..%2Fsecret.txt", "/etc/hosts", "nope.txt"):
        assert client.get(f"/jobs/{done_job}/files/{bad}").status_code == 404, bad


def test_symlink_out_of_job_dir_is_blocked(client: TestClient, done_job: str, tmp_paths: AppPaths) -> None:
    (tmp_paths.data / "secret.txt").write_text("secret", encoding="utf-8")
    (tmp_paths.jobs_dir / done_job / "link.txt").symlink_to(tmp_paths.data / "secret.txt")
    assert client.get(f"/jobs/{done_job}/files/link.txt").status_code == 404


def test_save_uses_native_dialog_when_available(tmp_paths: AppPaths, done_job: str) -> None:
    saved: list[Path] = []
    ctx = WebContext(
        paths=tmp_paths,
        open_folder=lambda p: None,
        vlm_configured=lambda: False,
        save_file=lambda p: saved.append(p) or True,
    )
    c = TestClient(create_app(TOKEN, ctx), base_url="http://127.0.0.1")
    c.cookies.set("rd_token", TOKEN)
    assert "Lưu file" in c.get(f"/jobs/{done_job}").text
    r = c.post(
        f"/jobs/{done_job}/save",
        content="rel=stems/vocals.wav",
        headers={**HX, "Content-Type": "application/x-www-form-urlencoded"},
    )
    assert "Đã lưu file" in r.text and saved == [
        (tmp_paths.jobs_dir / done_job / "stems" / "vocals.wav").resolve()
    ]
    bad = c.post(
        f"/jobs/{done_job}/save",
        content="rel=../../secret.txt",
        headers={**HX, "Content-Type": "application/x-www-form-urlencoded"},
    )
    assert bad.status_code == 404


def test_open_report_in_browser(client: TestClient, done_job: str, tmp_paths: AppPaths, opened: Any) -> None:
    assert client.post(f"/jobs/{done_job}/open-report", headers=HX).status_code == 204
    assert opened.paths == [(tmp_paths.jobs_dir / done_job / "report.html").resolve()]
