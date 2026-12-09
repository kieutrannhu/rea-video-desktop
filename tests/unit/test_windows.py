"""Windows-only behavior, tested on any OS by faking the platform bits."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from rea_desktop import desktop
from rea_desktop.core import connect, proc

NO_WINDOW = 0x08000000


class FakePopen:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args, self.kwargs = args, kwargs


@pytest.fixture
def popen() -> type[FakePopen]:
    cls = type("P", (FakePopen,), {})
    assert proc.patch_popen_no_window(cls, NO_WINDOW)
    return cls


def test_children_start_without_console_window(popen: type[FakePopen]) -> None:
    assert popen(["ffmpeg", "-i", "x"]).kwargs["creationflags"] == NO_WINDOW
    assert popen(["ffmpeg"], stdout=subprocess.PIPE, creationflags=0).kwargs["creationflags"] == NO_WINDOW


def test_explicit_flags_are_kept(popen: type[FakePopen]) -> None:
    assert popen(["x"], creationflags=0x200).kwargs["creationflags"] == 0x200


def test_patch_is_applied_once(popen: type[FakePopen]) -> None:
    assert not proc.patch_popen_no_window(popen, NO_WINDOW)
    assert popen(["x"]).kwargs == {"creationflags": NO_WINDOW}


def test_hide_child_windows_leaves_popen_alone_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proc, "IS_WINDOWS", False)
    before = subprocess.Popen.__init__
    proc.hide_child_windows()
    assert subprocess.Popen.__init__ is before


def test_subprocess_run_goes_through_the_patch(monkeypatch: pytest.MonkeyPatch) -> None:
    """subprocess.run builds a Popen, so the core's run(...) calls get the flag too."""
    seen: dict[str, Any] = {}

    class Recorder(subprocess.Popen):  # type: ignore[type-arg]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            seen.update(kwargs)
            super().__init__(*args, **{k: v for k, v in kwargs.items() if k != "creationflags"})

    proc.patch_popen_no_window(Recorder, NO_WINDOW)
    monkeypatch.setattr(subprocess, "Popen", Recorder)
    subprocess.run([sys.executable, "-c", "pass"], check=True)
    assert seen["creationflags"] == NO_WINDOW


def test_missing_std_streams_get_a_sink(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    proc.ensure_std_streams()
    print("no crash")  # noqa: T201
    sys.stderr.write("no crash\n")
    assert sys.stdout is not None and sys.stderr is not None


@pytest.mark.parametrize(
    ("versions", "ok"),
    [
        ([], False),
        (["0.0.0.0"], False),
        (["86.0.621.0"], False),
        (["garbage"], False),
        (["86.0.622.0"], True),
        (["0", "131.0.2903.70"], True),
    ],
)
def test_webview2_version_check(versions: list[str], ok: bool) -> None:
    assert desktop.webview2_ok(lambda: versions) is ok


def test_windows_app_without_webview2_explains_instead_of_opening(monkeypatch: pytest.MonkeyPatch) -> None:
    told: list[bool] = []
    monkeypatch.setattr(desktop.sys, "platform", "win32")
    monkeypatch.setattr(desktop, "_read_webview2_versions", lambda: [])
    monkeypatch.setattr(desktop, "_tell_webview2_missing", lambda: told.append(True))
    assert desktop.run_desktop() == 1
    assert told == [True]


def test_packaged_windows_app_points_ai_apps_to_console_exe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gui = tmp_path / "rea-desktop" / "rea-desktop.exe"
    gui.parent.mkdir()
    gui.touch()
    (gui.parent / connect.WINDOWS_CLI_EXE).touch()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(gui))
    monkeypatch.setattr(sys, "platform", "win32")
    assert connect.mcp_command() == (str(gui.parent / connect.WINDOWS_CLI_EXE), ["mcp"])
    monkeypatch.setattr(sys, "platform", "darwin")
    assert connect.mcp_command() == (str(gui), ["mcp"])


def test_cp1252_pipe_is_switched_to_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (first Windows CI run): `rea-desktop-cli.exe analyze --json` through a pipe crashed with
    UnicodeEncodeError on a Vietnamese file name, because the pipe used cp1252."""
    import io

    raw = io.BytesIO()
    pipe = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", pipe)
    proc.ensure_std_streams()
    print("video thử nghiệm")  # noqa: T201
    sys.stdout.flush()
    assert raw.getvalue().decode("utf-8").strip() == "video thử nghiệm"


def test_analyze_reads_streams_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (first Windows CI run): run_analyze bound sys.stderr (None in a windowed app) at import;
    the progress printer then crashed and the frozen app hung on its error dialog."""
    import inspect

    from rea_desktop import cli

    params = inspect.signature(cli.run_analyze).parameters
    assert params["out"].default is None and params["err"].default is None
