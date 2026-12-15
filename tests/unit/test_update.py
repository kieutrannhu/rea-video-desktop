"""In-app updates (core/update.py): picking a release, checking the signature and checksum, installing.

No network: GitHub's answers and downloads are fakes; signatures use a key made for each test.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from rea_desktop.core import update as upd
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.settings import Settings
from rea_desktop.core.update import UpdateError, Updater, pick_release, verify_sums

INSTALLER = b"new installer bytes " * 100
MAC = "rea-desktop-0.2.0rc2-mac-arm64.dmg"
WIN = "rea-desktop-setup-0.2.0rc2-windows-x64.exe"


def asset(name: str, size: int = 10) -> dict[str, Any]:
    return {"name": name, "size": size, "browser_download_url": f"https://example.test/{name}"}


def release(
    tag: str, *, pre: bool = False, draft: bool = False, names: tuple[str, ...] = ()
) -> dict[str, Any]:
    names = names or (
        MAC.replace("0.2.0rc2", str(upd.parse_version(tag) or tag)),
        WIN,
        "SHA256SUMS",
        "SHA256SUMS.sig",
    )
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": pre,
        "body": "## New\n- faster",
        "html_url": f"https://github.com/x/y/releases/tag/{tag}",
        "assets": [asset(n, len(INSTALLER)) for n in names],
    }


# ---- picking a release ---------------------------------------------------------------------------------


def test_newest_published_release_above_the_current_one() -> None:
    rels = [release("v0.1.0"), release("v0.3.0"), release("v0.2.0"), release("v0.4.0", draft=True)]
    got = pick_release(rels, "0.1.0", include_prerelease=False, platform="darwin")
    assert got is not None and got.version == "0.3.0" and got.installer_name.endswith("-mac-arm64.dmg")


def test_nothing_newer() -> None:
    assert pick_release([release("v0.1.0")], "0.1.0", False, "darwin") is None
    assert pick_release([release("v0.0.9")], "0.1.0", False, "darwin") is None
    assert pick_release("not a list", "0.1.0", False, "darwin") is None


def test_test_versions_only_when_asked() -> None:
    rels = [release("v0.2.0-rc.2", pre=True)]
    assert pick_release(rels, "0.2.0rc1", False, "darwin") is None
    got = pick_release(rels, "0.2.0rc1", True, "darwin")
    assert got is not None and got.version == "0.2.0rc2" and got.prerelease
    # a final version is newer than its test versions
    assert pick_release([release("v0.2.0")], "0.2.0rc2", False, "darwin") is not None


def test_release_without_installer_or_signature_is_skipped() -> None:
    no_sig = release("v0.3.0", names=(MAC, WIN, "SHA256SUMS"))
    no_win = release("v0.3.0", names=(MAC, "SHA256SUMS", "SHA256SUMS.sig"))
    assert pick_release([no_sig], "0.1.0", False, "darwin") is None
    assert pick_release([no_win], "0.1.0", False, "win32") is None
    got = pick_release([no_win], "0.1.0", False, "darwin")
    assert got is not None


def test_bad_tags_are_ignored() -> None:
    assert pick_release([release("latest"), {"draft": False}], "0.1.0", True, "darwin") is None


# ---- signature and checksum ----------------------------------------------------------------------------


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def pub_hex(key: Ed25519PrivateKey) -> str:
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw.hex()


def sums_for(files: dict[str, bytes]) -> bytes:
    return "".join(f"{hashlib.sha256(b).hexdigest()}  {n}\n" for n, b in files.items()).encode()


def test_signed_sums_are_read(key: Ed25519PrivateKey) -> None:
    sums = sums_for({MAC: INSTALLER})
    assert verify_sums(sums, key.sign(sums), pub_hex(key)) == {MAC: hashlib.sha256(INSTALLER).hexdigest()}


def test_wrong_or_missing_signature_is_refused(key: Ed25519PrivateKey) -> None:
    sums = sums_for({MAC: INSTALLER})
    other = Ed25519PrivateKey.generate()
    for sig in (other.sign(sums), b"", key.sign(sums + b"x")):
        with pytest.raises(UpdateError) as e:
            verify_sums(sums, sig, pub_hex(key))
        assert e.value.key == "upd_err_signature"


def test_the_built_in_public_key_is_a_valid_ed25519_key() -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    Ed25519PublicKey.from_public_bytes(bytes.fromhex(upd.PUBLIC_KEY_HEX))


# ---- the Updater ---------------------------------------------------------------------------------------


class FakeGitHub:
    def __init__(self, key: Ed25519PrivateKey, releases: list[dict[str, Any]], installer: bytes = INSTALLER):
        self.releases = releases
        self.installer = installer
        self.sums = sums_for({MAC: INSTALLER, WIN: INSTALLER})
        self.sig = key.sign(self.sums)
        self.calls: list[str] = []
        self.down = False

    def fetch(self, url: str) -> bytes:
        self.calls.append(url)
        if self.down:
            raise OSError("offline")
        if url == upd.RELEASES_API:
            return json.dumps(self.releases).encode()
        if url.endswith("SHA256SUMS"):
            return self.sums
        if url.endswith("SHA256SUMS.sig"):
            return self.sig
        raise AssertionError(url)

    def download(self, url: str, dest: Path, on_bytes: Any) -> None:
        self.calls.append(url)
        dest.write_bytes(self.installer)
        on_bytes(len(self.installer))


def make(tmp_paths: AppPaths, key: Ed25519PrivateKey, gh: FakeGitHub, **prefs: bool) -> Updater:
    settings = Settings()
    for k, v in prefs.items():
        setattr(settings.updates, k, v)
    return Updater(
        tmp_paths,
        lambda: settings,
        fetch=gh.fetch,
        download_file=gh.download,
        public_key_hex=pub_hex(key),
        current="0.2.0rc1",
        platform="darwin",
    )


def test_check_then_download_and_verify(tmp_paths: AppPaths, key: Ed25519PrivateKey) -> None:
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    u = make(tmp_paths, key, gh, prerelease=True)
    st = u.check()
    assert st.status == "available" and st.release is not None and st.release.version == "0.2.0rc2"
    assert not any(c.endswith(".dmg") for c in gh.calls)  # nothing downloaded until asked
    st = u.download()
    assert st.status == "ready" and st.percent == 100
    path = Path(st.installer)
    assert path.read_bytes() == INSTALLER and path.parent == tmp_paths.cache / "updates" / "0.2.0rc2"


def test_damaged_download_is_deleted(tmp_paths: AppPaths, key: Ed25519PrivateKey) -> None:
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)], installer=b"tampered")
    u = make(tmp_paths, key, gh, prerelease=True)
    u.check()
    st = u.download()
    assert st.status == "failed" and st.error == "upd_err_checksum"
    assert not list((tmp_paths.cache / "updates").rglob("*.dmg"))


def test_bad_signature_stops_before_downloading(tmp_paths: AppPaths, key: Ed25519PrivateKey) -> None:
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    gh.sig = Ed25519PrivateKey.generate().sign(gh.sums)
    u = make(tmp_paths, key, gh, prerelease=True)
    u.check()
    st = u.download()
    assert st.status == "failed" and st.error == "upd_err_signature"
    assert not any(c.endswith(".dmg") for c in gh.calls)


def test_offline_check_says_so_quietly(tmp_paths: AppPaths, key: Ed25519PrivateKey) -> None:
    gh = FakeGitHub(key, [])
    gh.down = True
    st = make(tmp_paths, key, gh).check()
    assert st.status == "failed" and st.error == "upd_err_network" and not st.has_update


def test_up_to_date(tmp_paths: AppPaths, key: Ed25519PrivateKey) -> None:
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    st = make(tmp_paths, key, gh).check()  # test versions not wanted
    assert st.status == "current" and st.release is None and st.checked_at > 0


def test_automatic_mode_downloads_right_away(tmp_paths: AppPaths, key: Ed25519PrivateKey) -> None:
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    st = make(tmp_paths, key, gh, prerelease=True, auto=True).check()
    assert st.status == "ready"


def test_install_waits_for_jobs_and_needs_the_packaged_app(
    tmp_paths: AppPaths, key: Ed25519PrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    u = make(tmp_paths, key, FakeGitHub(key, []))
    assert u.blocked_reason(0) == "upd_err_not_packaged"  # tests run from source
    monkeypatch.setattr(upd, "frozen", lambda: True)
    monkeypatch.setattr(upd, "other_app_processes", lambda: [])
    assert u.blocked_reason(1) == "upd_wait_jobs"
    assert u.blocked_reason(0) is None
    monkeypatch.setattr(upd, "other_app_processes", lambda: ["rea-desktop-cli.exe"])
    assert u.blocked_reason(0) == "upd_wait_mcp"
    with pytest.raises(UpdateError):
        u.install()


def test_install_starts_the_helper_once(
    tmp_paths: AppPaths, key: Ed25519PrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    u = make(tmp_paths, key, gh, prerelease=True, auto=True)
    u.check()
    launched: list[tuple[Path, bool]] = []
    monkeypatch.setattr(upd, "frozen", lambda: True)
    monkeypatch.setattr(upd, "other_app_processes", lambda: [])
    monkeypatch.setattr(upd, "mac_can_replace", lambda: True)
    monkeypatch.setattr(
        upd, "launch_installer", lambda path, work, relaunch: launched.append((path, relaunch))
    )
    assert u.install_on_exit(busy_jobs=1) is False  # a job still running: not now
    assert u.install_on_exit(busy_jobs=0) is True
    assert launched and launched[0][1] is False  # closing the app: do not reopen it
    assert u.install_on_exit(busy_jobs=0) is False  # already started


def test_install_on_exit_only_in_automatic_mode(
    tmp_paths: AppPaths, key: Ed25519PrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    u = make(tmp_paths, key, gh, prerelease=True)
    u.check()
    u.download()
    monkeypatch.setattr(upd, "frozen", lambda: True)
    monkeypatch.setattr(upd, "launch_installer", lambda *a: pytest.fail("must not install"))
    assert u.install_on_exit(busy_jobs=0) is False


def test_old_installers_are_cleaned_but_one_is_kept(tmp_paths: AppPaths, key: Ed25519PrivateKey) -> None:
    folder = tmp_paths.cache / "updates"
    for v in ("0.1.5", "0.1.9"):
        (folder / v).mkdir(parents=True)
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    u = make(tmp_paths, key, gh, prerelease=True)
    u.check()
    u.download()
    left = sorted(d.name for d in folder.iterdir())
    assert "0.2.0rc2" in left and len(left) == 2


def test_mac_helper_script_swaps_the_app_and_reopens() -> None:
    s = upd.MAC_SCRIPT
    assert 'kill -0 "$pid"' in s and "hdiutil attach" in s and 'ditto "$mnt/rea-desktop.app"' in s
    assert 'mv "$old" "$target"' in s  # puts the old app back if the swap fails
    assert "-force" in s and 'rmdir "$mnt"' in s  # the disk image never stays attached
    assert "-VERYSILENT" not in s and "/VERYSILENT" in upd.WIN_SCRIPT and "relaunch" in upd.WIN_SCRIPT


def test_installer_names_match_what_ci_builds() -> None:
    assert upd.installer_suffix("darwin") == "-mac-arm64.dmg"
    assert upd.installer_suffix("win32") == "-windows-x64.exe"
    iss = (Path(__file__).resolve().parents[2] / "packaging" / "rea-desktop.iss").read_text(
        encoding="utf-8-sig"
    )
    assert "OutputBaseFilename=rea-desktop-setup-{#AppVersion}-windows-x64" in iss
    assert "IsRelaunch" in iss and "{param:relaunch|0}" in iss


def test_the_download_button_answer_already_shows_progress(
    tmp_paths: AppPaths, key: Ed25519PrivateKey
) -> None:
    """Bug found by the browser test: the thread had not started yet, so the page did not poll."""
    import threading

    gate = threading.Event()
    gh = FakeGitHub(key, [release("v0.2.0-rc.2", pre=True)])
    real = gh.download
    gh.download = lambda url, dest, on_bytes: (gate.wait(5), real(url, dest, on_bytes))  # type: ignore[method-assign]
    u = make(tmp_paths, key, gh, prerelease=True)
    u.check()
    assert u.start_download() is True
    assert u.snapshot().status == "downloading"
    gate.set()
