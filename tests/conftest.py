from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import keyring
import keyring.backend
import keyring.errors
import pytest

from rea_desktop.core.i18n import using_lang
from rea_desktop.core.jobs import JobStore
from rea_desktop.core.paths import AppPaths

REPO = Path(__file__).resolve().parents[1]
# 16.9 s, 9 shots; source in tests/fixtures/README.md
SAMPLE_VIDEO = REPO / "tests" / "fixtures" / "sample-ai-fashion.mp4"


@pytest.fixture(scope="session")
def many_shots_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """60 one-second shots made with ffmpeg: more frames than one ffmpeg call can extract (vendor/PATCHES.md #2)."""
    import shutil
    import subprocess

    from rea_desktop.core.proc import ffmpeg_dir, no_window_flags

    out = tmp_path_factory.mktemp("nhiều cảnh") / "60 cảnh.mp4"
    # a new hue, rotation and box position every second: the core cuts there
    filters = (
        r"hue=H=floor(t)*2.4:s=1+mod(floor(t)\,3),rotate=PI*mod(floor(t)\,2):ow=640:oh=360,"
        r"drawbox=x=mod(floor(t)*97\,560):y=mod(floor(t)*53\,280):w=80:h=80:color=white@1:t=fill"
    )
    ffmpeg = shutil.which("ffmpeg", path=str(ffmpeg_dir()))
    assert ffmpeg, "ffmpeg not found"
    cmd = [str(ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=60"]
    cmd += ["-f", "lavfi", "-i", "sine=frequency=330:duration=60", "-vf", filters]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "28", "-c:a", "aac", "-shortest", str(out)]
    subprocess.run(cmd, check=True, timeout=300, creationflags=no_window_flags())
    return out


@pytest.fixture(autouse=True)
def vietnamese_ui() -> Iterator[None]:
    """Most tests check the Vietnamese texts; English has its own tests (tests/web/test_english.py)."""
    with using_lang("vi"):
        yield


@pytest.fixture
def tmp_paths(tmp_path: Path) -> AppPaths:
    # A Vietnamese name with spaces on purpose (rules: cross-platform.md / testing.md).
    root = tmp_path / "Dữ liệu thử nghiệm"
    paths = AppPaths(data=root / "data", cache=root / "cache", config=root / "config", logs=root / "logs")
    # the window follows settings.json: Vietnamese here, like the tests expect (the app default is English)
    paths.settings_file.parent.mkdir(parents=True, exist_ok=True)
    paths.settings_file.write_text('{"ui_language": "vi"}', encoding="utf-8")
    return paths


@pytest.fixture
def store(tmp_paths: AppPaths) -> Iterator[JobStore]:
    s = JobStore(tmp_paths)
    yield s
    s.close()


@pytest.fixture
def video(tmp_path: Path) -> Path:
    """A fake 'video' file: enough for job bookkeeping tests that never run the core."""
    p = tmp_path / "Video quảng cáo nước ép.mp4"
    p.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 1000)
    return p


class MemoryKeyring(keyring.backend.KeyringBackend):
    """Tests must never read or write the developer's real Keychain / Credential Manager."""

    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.items.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.items[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self.items:
            raise keyring.errors.PasswordDeleteError(username)
        del self.items[(service, username)]


@pytest.fixture(autouse=True)
def memory_keyring(monkeypatch: pytest.MonkeyPatch) -> Iterator[MemoryKeyring]:
    previous = keyring.get_keyring()
    kr = MemoryKeyring()
    keyring.set_keyring(kr)
    for k in ("REA_VLM_BASE_URL", "REA_VLM_API_KEY", "REA_VLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    yield kr
    keyring.set_keyring(previous)
