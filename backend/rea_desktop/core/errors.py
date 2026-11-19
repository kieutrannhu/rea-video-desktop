"""App errors: a fixed `code` for programs and a Vietnamese `message` for people."""

from __future__ import annotations


class ReaDesktopError(Exception):
    code = "internal_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message


class DatabaseTooNewError(ReaDesktopError):
    code = "database_too_new"


class VideoNotFoundError(ReaDesktopError):
    code = "video_not_found"


class JobNotFoundError(ReaDesktopError):
    code = "job_not_found"


class InvalidJobStateError(ReaDesktopError):
    code = "invalid_job_state"


class FfmpegMissingError(ReaDesktopError):
    code = "ffmpeg_missing"
