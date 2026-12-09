from __future__ import annotations

import asyncio

import pytest

from rea_desktop import __version__
from rea_desktop.adapters.rea import CORE_COMMIT, core_info
from rea_desktop.cli import build_parser, main
from rea_desktop.core.paths import app_paths
from rea_desktop.mcp.server import server


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_cli_has_planned_commands() -> None:
    parser = build_parser()
    for cmd in (["app"], ["mcp"], ["analyze", "x.mp4"], ["info"]):
        assert parser.parse_args(cmd).cmd == cmd[0]


def test_paths_are_absolute_and_distinct() -> None:
    p = app_paths()
    dirs = [p.data, p.cache, p.config, p.logs]
    assert all(d.is_absolute() for d in dirs)
    assert p.jobs_db.parent == p.data
    assert p.models_dir.parent == p.cache


def test_core_is_importable_at_pinned_commit() -> None:
    info = core_info()
    assert info["commit"] == CORE_COMMIT[:7] == "ac47077"
    assert info["package_version"]


def test_mcp_lists_info_tool() -> None:
    tools = asyncio.run(server.list_tools())
    assert "get_app_info" in {t.name for t in tools}


def test_finder_process_serial_argument_is_ignored() -> None:
    from rea_desktop.cli import _clean_argv

    assert _clean_argv(["-psn_0_12345"]) == []
    assert _clean_argv(["analyze", "x.mp4", "-psn_0_1"]) == ["analyze", "x.mp4"]
