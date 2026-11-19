"""Data types that cross module boundaries (docs/03-data.md)."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def finished(self) -> bool:
        return self in (JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED)


class JobKind(StrEnum):
    ANALYZE = "analyze"
    SEPARATE_AUDIO = "separate_audio"


class JobOptions(BaseModel):
    lang: str = "en"
    use_vlm: bool = False
    ocr: bool = True
    asr: bool = True


class Job(BaseModel):
    """One row of the `jobs` table. Field names match the column names."""

    id: str
    kind: JobKind = JobKind.ANALYZE
    status: JobStatus = JobStatus.QUEUED
    video_path: str
    video_name: str
    video_size: int = Field(ge=0)
    video_mtime: float
    video_fingerprint: str | None = None
    duration_s: float | None = None
    options: JobOptions = Field(default_factory=JobOptions)
    core_version: str
    app_version: str
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    progress: float = Field(default=0.0, ge=0.0, le=1.0)
    stage: str | None = None
    worker_pid: int | None = None
    heartbeat_at: str | None = None
    cancel_requested: bool = False
    error_code: str | None = None
    error_message: str | None = None
    shot_count: int | None = None
    made_summary: dict[str, float] | None = None
    vlm_used: bool = False
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    result_bytes: int | None = None


class AnalysisSummary(BaseModel):
    """What the adapter reads back from a finished rea-video run."""

    shot_count: int
    duration_s: float | None = None
    made_summary: dict[str, float]
    vlm_used: bool


class ShotView(BaseModel):
    """One shot as the Result screen shows it. File paths are relative to the job folder."""

    index: int
    start_s: float
    end_s: float
    made: str | None = None
    p: float | None = None
    low_confidence: bool = False
    thumb: str | None = None
    sheet: str | None = None
    verdict: str | None = None
    prompt: str | None = None


class SpeechLine(BaseModel):
    start_s: float
    end_s: float
    text: str


class ResultView(BaseModel):
    shots: list[ShotView]
    audio_files: dict[str, str] = Field(default_factory=dict)  # "vocals" / "music" / "effects" -> path
    bpm: float | None = None
    voice_present: bool | None = None
    music_present: bool | None = None
    subtitles_file: str | None = None
    speech: list[SpeechLine] = Field(default_factory=list)
    remake_md: str | None = None
    has_report: bool = False
