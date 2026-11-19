from __future__ import annotations

import json
from pathlib import Path

import pytest

from rea_desktop.core.db import SCHEMA_VERSION, connect, schema_version
from rea_desktop.core.errors import DatabaseTooNewError
from rea_desktop.core.settings import Settings, load_settings, save_settings


def test_new_database_gets_current_schema(tmp_path: Path) -> None:
    conn = connect(tmp_path / "jobs.db")
    assert schema_version(conn) == SCHEMA_VERSION
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
    assert {"id", "status", "video_fingerprint", "cancel_requested", "made_summary"} <= cols


def test_reopening_is_a_no_op(tmp_path: Path) -> None:
    connect(tmp_path / "jobs.db").close()
    conn = connect(tmp_path / "jobs.db")
    assert schema_version(conn) == SCHEMA_VERSION
    assert not list(tmp_path.glob("jobs.db.bak-*"))


def test_refuses_database_from_newer_app(tmp_path: Path) -> None:
    conn = connect(tmp_path / "jobs.db")
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    conn.close()
    with pytest.raises(DatabaseTooNewError):
        connect(tmp_path / "jobs.db")


def test_status_check_constraint(tmp_path: Path) -> None:
    conn = connect(tmp_path / "jobs.db")
    with pytest.raises(Exception, match="CHECK"):
        conn.execute(
            "INSERT INTO jobs (id, kind, status, video_path, video_name, video_size, video_mtime, options, "
            "core_version, app_version, created_at) VALUES ('x','analyze','bogus','p','n',1,0,'{}','c','a','t')"
        )


def test_settings_defaults_when_missing(tmp_path: Path) -> None:
    got = load_settings(tmp_path / "settings.json")
    assert got.settings == Settings() and got.broken_backup is None
    assert got.settings.max_concurrent_jobs == 1 and not got.settings.ui.sidebar_collapsed


def test_settings_ignore_unknown_and_fill_missing(tmp_path: Path) -> None:
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"max_concurrent_jobs": 2, "from_the_future": True, "ui": {}}), encoding="utf-8")
    s = load_settings(f).settings
    assert s.max_concurrent_jobs == 2 and s.vlm.enabled is False


def test_broken_settings_set_aside(tmp_path: Path) -> None:
    f = tmp_path / "settings.json"
    f.write_text("{not json", encoding="utf-8")
    got = load_settings(f)
    assert got.settings == Settings()
    assert got.broken_backup and (tmp_path / got.broken_backup).is_file()
    assert not f.exists()


def test_settings_roundtrip(tmp_path: Path) -> None:
    f = tmp_path / "cấu hình" / "settings.json"
    s = Settings()
    s.ui.sidebar_collapsed = True
    save_settings(f, s)
    assert load_settings(f).settings.ui.sidebar_collapsed is True


def test_many_first_openers_at_once(tmp_path: Path) -> None:
    """Regression: on the very first launch the window, its worker and an MCP server open a brand-new
    jobs.db at the same moment. Switching to WAL / creating the schema raced into 'database is locked'
    (seen once in the Playwright run on 20/11/2026)."""
    import threading

    for round_ in range(15):
        db = tmp_path / f"r{round_}" / "jobs.db"
        errors: list[BaseException] = []
        start = threading.Event()

        def open_db(
            db: Path = db, start: threading.Event = start, errors: list[BaseException] = errors
        ) -> None:
            start.wait()
            try:
                connect(db).execute("SELECT COUNT(*) FROM jobs").fetchone()
            except BaseException as exc:  # collect, assert below
                errors.append(exc)

        threads = [threading.Thread(target=open_db) for _ in range(12)]
        for t in threads:
            t.start()
        start.set()
        for t in threads:
            t.join()
        assert not errors, errors
