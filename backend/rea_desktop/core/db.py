"""SQLite storage for jobs: schema, connection settings and migrations (docs/03-data.md, sections 3 and 7)."""

from __future__ import annotations

import logging
import shutil
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

from rea_desktop.core.errors import DatabaseTooNewError

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1

_SCHEMA_V1 = """
CREATE TABLE jobs (
  id                TEXT PRIMARY KEY,
  kind              TEXT NOT NULL CHECK (kind IN ('analyze', 'separate_audio')),
  status            TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
  video_path        TEXT NOT NULL,
  video_name        TEXT NOT NULL,
  video_size        INTEGER NOT NULL CHECK (video_size >= 0),
  video_mtime       REAL NOT NULL,
  video_fingerprint TEXT,
  duration_s        REAL,
  options           TEXT NOT NULL,
  core_version      TEXT NOT NULL,
  app_version       TEXT NOT NULL,
  created_at        TEXT NOT NULL,
  started_at        TEXT,
  finished_at       TEXT,
  progress          REAL NOT NULL DEFAULT 0 CHECK (progress >= 0 AND progress <= 1),
  stage             TEXT,
  worker_pid        INTEGER,
  heartbeat_at      TEXT,
  cancel_requested  INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0, 1)),
  error_code        TEXT,
  error_message     TEXT,
  shot_count        INTEGER,
  made_summary      TEXT,
  vlm_used          INTEGER NOT NULL DEFAULT 0 CHECK (vlm_used IN (0, 1)),
  reviewed_by       TEXT,
  reviewed_at       TEXT,
  result_bytes      INTEGER
);
CREATE INDEX jobs_status ON jobs (status);
CREATE INDEX jobs_created_at ON jobs (created_at DESC);
CREATE INDEX jobs_fingerprint ON jobs (video_fingerprint);
"""


def _run_statements(conn: sqlite3.Connection, script: str) -> None:
    # Not executescript(): it COMMITs first, which would end the migration transaction early.
    for stmt in script.split(";"):
        if stmt.strip():
            conn.execute(stmt)


def _create_v1(conn: sqlite3.Connection) -> None:
    _run_statements(conn, _SCHEMA_V1)


# MIGRATIONS[n] upgrades a database at version n to n + 1. Version 0 is an empty file.
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {0: _create_v1}


SETUP_RETRY_S = 10.0


def connect(path: Path) -> sqlite3.Connection:
    """Open the jobs database, upgrading it if needed. Safe to share between processes (WAL).

    On the very first launch several openers (window, worker, MCP server) can meet a brand-new file.
    Switching it to WAL and creating the schema can then report "database is locked" without waiting
    for the busy timeout, so the setup is retried for a few seconds before giving up.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0, isolation_level=None)  # autocommit; explicit BEGIN where needed
    conn.row_factory = sqlite3.Row
    deadline = time.monotonic() + SETUP_RETRY_S
    delay = 0.02
    while True:
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            migrate(conn, path)
            return conn
        except sqlite3.OperationalError as exc:
            retryable = "locked" in str(exc) or "busy" in str(exc)
            if not retryable or time.monotonic() > deadline:
                conn.close()
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.5)


def schema_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn: sqlite3.Connection, path: Path | None = None) -> None:
    current = schema_version(conn)
    if current > SCHEMA_VERSION:
        raise DatabaseTooNewError(
            f"Dữ liệu được tạo bởi bản app mới hơn (cấu trúc v{current}, bản này hiểu tới v{SCHEMA_VERSION}). "
            "Hãy cài bản rea-desktop mới hơn."
        )
    if current == SCHEMA_VERSION:
        return
    if current > 0 and path is not None and path.is_file():
        backup = path.with_name(f"{path.name}.bak-v{current}")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        shutil.copy2(path, backup)
        log.info("backed up %s before migrating from v%d", backup.name, current)
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Re-read inside the write lock: another process may have migrated meanwhile.
        version = schema_version(conn)
        while version < SCHEMA_VERSION:
            MIGRATIONS[version](conn)
            version += 1
            conn.execute(f"PRAGMA user_version = {version}")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
