"""Library telemetry is off in every rea-desktop process (privacy rule: nothing leaves the computer)."""

from __future__ import annotations

import os

import pytest

from rea_desktop.cli import main
from rea_desktop.core.net import TELEMETRY_OFF, disable_library_telemetry


def test_disable_library_telemetry_sets_the_switches(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in TELEMETRY_OFF:
        monkeypatch.delenv(name, raising=False)
    disable_library_telemetry()
    assert all(os.environ[k] == v for k, v in TELEMETRY_OFF.items())
    # onnxruntime sends events to mobile.events.data.microsoft.com without it
    assert os.environ["ORT_DISABLE_TELEMETRY"] == "1"


def test_every_command_turns_telemetry_off_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ORT_DISABLE_TELEMETRY", raising=False)
    with pytest.raises(SystemExit):
        main(["--help"])  # stops while parsing arguments, after the switch is set
    assert os.environ["ORT_DISABLE_TELEMETRY"] == "1"
