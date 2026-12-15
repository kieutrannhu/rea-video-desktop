"""In-app updates (F10, docs/plan-auto-update.md): check GitHub Releases, download the installer for this OS,
verify it, install it over the running app and open the new version.

Trust: CI signs SHA256SUMS with an Ed25519 key that only exists as a GitHub Actions secret (and the owner's
backup). The public half is below. An installer is used only if SHA256SUMS carries a valid signature and the
installer's SHA-256 is listed in it, so a stolen GitHub account alone cannot push a malicious update.

Network: one GET to api.github.com per check (no user data), then the download when the user asks for it (or
when "Update automatically" is on). Nothing else (rules: security-privacy.md).

Only the window process runs the Updater (desktop.py). Installing needs the packaged app; from source the
screen says to use git instead.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from packaging.version import InvalidVersion, Version

from rea_desktop import __version__
from rea_desktop.core.paths import AppPaths
from rea_desktop.core.proc import IS_WINDOWS, no_window_flags

log = logging.getLogger(__name__)

REPO = "kieutrannhu/rea-video-desktop"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases?per_page=20"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
# Ed25519 public key that verifies SHA256SUMS.sig (the private key is the CI secret UPDATE_SIGNING_KEY)
PUBLIC_KEY_HEX = "80896ea6865c2b3fc293635f187227c170ea31417d1cff1cfa84e2416f166e53"
SUMS = "SHA256SUMS"
SIG = "SHA256SUMS.sig"
CHECK_EVERY_S = 24 * 3600
FIRST_CHECK_DELAY_S = 5
TIMEOUT_S = 20
CHUNK = 256 * 1024
MAX_NOTES = 20_000

Status = Literal["idle", "checking", "current", "available", "downloading", "ready", "failed"]
Fetch = Callable[[str], bytes]


class UpdateError(Exception):
    """`key` is an i18n key: the Updater runs on threads, the screen translates it in its own language."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


# ---- releases ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Release:
    version: str
    tag: str
    notes: str
    prerelease: bool
    page_url: str
    installer_name: str
    installer_url: str
    installer_size: int
    sums_url: str
    sig_url: str


def installer_suffix(platform: str = sys.platform) -> str:
    return "-windows-x64.exe" if platform == "win32" else "-mac-arm64.dmg"


def parse_version(text: str) -> Version | None:
    try:
        return Version(text.removeprefix("v"))
    except InvalidVersion:
        return None


def pick_release(
    releases: Any, current: str, include_prerelease: bool, platform: str = sys.platform
) -> Release | None:
    """The newest published release above `current` that has an installer for this OS, SHA256SUMS and its
    signature. Drafts never count; pre-releases only when the user asked for test versions."""
    if not isinstance(releases, list):
        return None
    now = parse_version(current)
    best: tuple[Version, Release] | None = None
    for r in releases:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        pre = bool(r.get("prerelease"))
        v = parse_version(str(r.get("tag_name") or ""))
        if v is None or (pre and not include_prerelease) or (v.is_prerelease and not include_prerelease):
            continue
        if now is not None and v <= now:
            continue
        assets = {
            str(a.get("name")): a for a in r.get("assets") or [] if isinstance(a, dict) and a.get("name")
        }
        installer = next((a for n, a in assets.items() if n.endswith(installer_suffix(platform))), None)
        if installer is None or SUMS not in assets or SIG not in assets:
            continue
        rel = Release(
            version=str(v),
            tag=str(r.get("tag_name")),
            notes=str(r.get("body") or "")[:MAX_NOTES],
            prerelease=pre or v.is_prerelease,
            page_url=str(r.get("html_url") or RELEASES_PAGE),
            installer_name=str(installer["name"]),
            installer_url=str(installer.get("browser_download_url") or ""),
            installer_size=int(installer.get("size") or 0),
            sums_url=str(assets[SUMS].get("browser_download_url") or ""),
            sig_url=str(assets[SIG].get("browser_download_url") or ""),
        )
        if best is None or v > best[0]:
            best = (v, rel)
    return best[1] if best else None


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url, headers={"User-Agent": f"rea-desktop/{__version__}", "Accept": "application/vnd.github+json"}
    )


def http_get(url: str) -> bytes:
    with urllib.request.urlopen(_request(url), timeout=TIMEOUT_S) as resp:  # noqa: S310 (fixed https URLs)
        return resp.read()


def http_download(url: str, dest: Path, on_bytes: Callable[[int], None]) -> None:
    part = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(_request(url), timeout=TIMEOUT_S) as resp, part.open("wb") as f:  # noqa: S310
        got = 0
        while chunk := resp.read(CHUNK):
            f.write(chunk)
            got += len(chunk)
            on_bytes(got)
    part.replace(dest)


# ---- verification --------------------------------------------------------------------------------------


def verify_sums(sums: bytes, sig: bytes, public_key_hex: str = PUBLIC_KEY_HEX) -> dict[str, str]:
    """{file name: sha256 hex} from a SHA256SUMS whose Ed25519 signature is valid; UpdateError otherwise."""
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex)).verify(sig, sums)
    except (InvalidSignature, ValueError) as exc:
        raise UpdateError("upd_err_signature") from exc
    listed: dict[str, str] = {}
    for line in sums.decode("utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 2 and len(parts[0]) == 64:
            listed[parts[1].lstrip("*")] = parts[0].lower()
    return listed


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


# ---- installing ----------------------------------------------------------------------------------------


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def mac_app_bundle() -> Path | None:
    """/Applications/rea-desktop.app when running from the packaged app (…/Contents/MacOS/rea-desktop)."""
    exe = Path(sys.executable).resolve()
    app = exe.parents[2] if len(exe.parents) > 2 else None
    return app if app is not None and app.suffix == ".app" else None


MAC_SCRIPT = r"""#!/bin/sh
# rea-desktop updater: wait for the app to quit, swap the .app for the one in the disk image, reopen it.
pid="$1"; dmg="$2"; target="$3"; relaunch="$4"
exec >"$(dirname "$0")/update.log" 2>&1
say() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*"; }
say "waiting for the app (pid $pid) to quit"
while kill -0 "$pid" 2>/dev/null; do sleep 0.3; done
mnt="$(mktemp -d)"
say "opening $dmg"
hdiutil attach -nobrowse -readonly -noautoopen -mountpoint "$mnt" "$dmg" >/dev/null || { say "attach failed"; open "$dmg"; exit 1; }
new="$target.new"; old="$target.old"
rm -rf "$new" "$old"
if ditto "$mnt/rea-desktop.app" "$new" && mv "$target" "$old"; then
  if mv "$new" "$target"; then rm -rf "$old"; say "app replaced"; else mv "$old" "$target"; say "swap failed, old app kept"; fi
else
  say "copy failed, old app kept"
fi
rm -rf "$new"
# Spotlight may still be reading the image: try a few times, then force it
for i in 1 2 3 4 5; do hdiutil detach "$mnt" -quiet && break; sleep 2; done
[ -d "$mnt" ] && { hdiutil detach "$mnt" -force -quiet; rmdir "$mnt"; }
say "disk image closed"
[ "$relaunch" = "1" ] && { say "reopening the app"; open "$target"; }
exit 0
"""

WIN_SCRIPT = r"""param([int]$AppPid, [string]$Setup, [int]$Relaunch)
# rea-desktop updater: wait for the app to quit, then run the new installer silently over it.
Start-Transcript -Path (Join-Path $PSScriptRoot "update.log") -Force | Out-Null
Wait-Process -Id $AppPid -ErrorAction SilentlyContinue
$setupArgs = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/relaunch=$Relaunch")
Start-Process -FilePath $Setup -ArgumentList $setupArgs
"""


def other_app_processes() -> list[str]:
    """Windows: other rea-desktop processes from the install folder (an MCP server started by Claude or
    Codex) keep its files open, so the installer could not replace them."""
    if not (IS_WINDOWS and frozen()):
        return []
    import psutil

    folder = Path(sys.executable).resolve().parent
    me = os.getpid()
    found = []
    for p in psutil.process_iter(["pid", "exe", "name"]):
        with contextlib.suppress(psutil.Error, OSError, ValueError):
            exe = p.info.get("exe")
            if p.info["pid"] != me and exe and Path(exe).resolve().parent == folder:
                found.append(str(p.info.get("name") or Path(exe).name))
    return found


def launch_installer(installer: Path, work: Path, relaunch: bool) -> None:
    """Start the helper that installs once this process exits. The caller then closes the window."""
    work.mkdir(parents=True, exist_ok=True)
    pid = str(os.getpid())
    if IS_WINDOWS:
        script = work / "update.ps1"
        script.write_text(WIN_SCRIPT, encoding="utf-8")
        flags = no_window_flags() | getattr(subprocess, "DETACHED_PROCESS", 0)
        flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File"]
        cmd += [str(script), "-AppPid", pid, "-Setup", str(installer), "-Relaunch", "1" if relaunch else "0"]
        subprocess.Popen(cmd, creationflags=flags, close_fds=True)  # noqa: S603
        return
    app = mac_app_bundle()
    if app is None:
        raise UpdateError("upd_err_not_packaged")
    script = work / "update.sh"
    script.write_text(MAC_SCRIPT, encoding="utf-8")
    cmd = ["/bin/sh", str(script), pid, str(installer), str(app), "1" if relaunch else "0"]
    subprocess.Popen(cmd, start_new_session=True, close_fds=True)  # noqa: S603


def mac_can_replace() -> bool:
    app = mac_app_bundle()
    return app is not None and os.access(app.parent, os.W_OK) and os.access(app, os.W_OK)


# ---- state ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class UpdateState:
    status: Status = "idle"
    current: str = __version__
    release: Release | None = None
    done_bytes: int = 0
    total_bytes: int = 0
    error: str = ""  # i18n key
    checked_at: float = 0.0
    installer: str = ""  # verified file, when status == "ready"

    @property
    def percent(self) -> int:
        if self.status == "ready":
            return 100
        return min(99, round(100 * self.done_bytes / self.total_bytes)) if self.total_bytes else 0

    @property
    def has_update(self) -> bool:
        return self.release is not None and self.status in ("available", "downloading", "ready", "failed")


@dataclass
class Updater:
    paths: AppPaths
    settings: Callable[[], Any]  # -> Settings (its .updates)
    fetch: Fetch = http_get
    download_file: Callable[[str, Path, Callable[[int], None]], None] = http_download
    public_key_hex: str = PUBLIC_KEY_HEX
    current: str = __version__
    platform: str = sys.platform
    _state: UpdateState = field(default_factory=UpdateState)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _busy: threading.Lock = field(default_factory=threading.Lock)
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: threading.Thread | None = None
    launched: bool = False  # the install helper was started: do not start it again when the window closes

    def __post_init__(self) -> None:
        self._state = UpdateState(current=self.current)

    @property
    def folder(self) -> Path:
        return self.paths.cache / "updates"

    def snapshot(self) -> UpdateState:
        with self._lock:
            return self._state

    def _set(self, **changes: Any) -> None:
        with self._lock:
            self._state = replace(self._state, **changes)

    # ---- checking -------------------------------------------------------------------------------------

    def check(self) -> UpdateState:
        """Ask GitHub once. Network problems leave the last answer in place and are only logged."""
        if not self._busy.acquire(blocking=False):
            return self.snapshot()
        try:
            prefs = self.settings().updates
            self._set(status="checking", error="")
            try:
                data = json.loads(self.fetch(RELEASES_API).decode("utf-8"))
            except Exception as exc:  # offline, rate limited, GitHub down: try again later
                log.info("update check failed: %s", exc)
                self._set(status="failed", error="upd_err_network", checked_at=time.time())
                return self.snapshot()
            rel = pick_release(data, self.current, prefs.prerelease, self.platform)
            st = self.snapshot()
            if rel is None:
                self._set(status="current", release=None, checked_at=time.time())
            elif st.status == "ready" and st.release == rel:
                self._set(checked_at=time.time())
            else:
                self._set(status="available", release=rel, checked_at=time.time(), done_bytes=0)
                log.info("update available: %s", rel.version)
        finally:
            self._busy.release()
        if prefs.auto and self.snapshot().status == "available":
            self.download()
        return self.snapshot()

    def start(self) -> Updater:
        """Background checks: shortly after start, then every 24 h, while 'Check for updates' is on."""

        def loop() -> None:
            if self._stop.wait(FIRST_CHECK_DELAY_S):
                return
            while True:
                try:
                    if self.settings().updates.check:
                        self.check()
                except Exception:
                    log.exception("update check crashed")
                if self._stop.wait(CHECK_EVERY_S):
                    return

        self._thread = threading.Thread(target=loop, name="update-check", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def check_soon(self) -> threading.Thread:
        """Check on a thread now (after the update settings change), instead of at the next daily check."""
        t = threading.Thread(target=self.check, name="update-recheck", daemon=True)
        t.start()
        return t

    # ---- downloading ----------------------------------------------------------------------------------

    def download(self) -> UpdateState:
        """Download and verify the installer (blocking: call it on a thread)."""
        rel = self.snapshot().release
        if rel is None or not self._busy.acquire(blocking=False):
            return self.snapshot()
        try:
            folder = self.folder / rel.version
            folder.mkdir(parents=True, exist_ok=True)
            self._set(status="downloading", done_bytes=0, total_bytes=rel.installer_size, error="")
            listed = verify_sums(self.fetch(rel.sums_url), self.fetch(rel.sig_url), self.public_key_hex)
            want = listed.get(rel.installer_name)
            if not want:
                raise UpdateError("upd_err_signature")
            dest = folder / rel.installer_name
            if not (dest.is_file() and sha256_file(dest) == want):
                self.download_file(rel.installer_url, dest, lambda n: self._set(done_bytes=n))
                if sha256_file(dest) != want:
                    dest.unlink(missing_ok=True)
                    raise UpdateError("upd_err_checksum")
            self._set(status="ready", installer=str(dest), done_bytes=rel.installer_size)
            self._clean_old(keep=rel.version)
        except UpdateError as exc:
            log.warning("update %s: %s", rel.version, exc.key)
            self._set(status="failed", error=exc.key)
        except Exception as exc:
            log.warning("update %s download failed: %s", rel.version, exc)
            self._set(status="failed", error="upd_err_network")
        finally:
            self._busy.release()
        return self.snapshot()

    def start_download(self) -> bool:
        rel = self.snapshot().release
        if rel is None or self._busy.locked():
            return False
        # set now, so the page that answers this click already polls for progress
        self._set(status="downloading", done_bytes=0, total_bytes=rel.installer_size, error="")
        threading.Thread(target=self.download, name="update-download", daemon=True).start()
        return True

    def _clean_old(self, keep: str) -> None:
        """Keep this version's installer and the one before it (to go back by hand), drop the rest."""
        dirs = sorted(
            (d for d in self.folder.iterdir() if d.is_dir() and d.name != keep),
            key=lambda d: d.stat().st_mtime,
            reverse=True,
        )
        for d in dirs[1:]:
            shutil.rmtree(d, ignore_errors=True)

    # ---- installing -----------------------------------------------------------------------------------

    def install_on_exit(self, busy_jobs: int) -> bool:
        """'Update automatically': install a downloaded update when the window closes, without reopening."""
        try:
            if self.launched or not self.settings().updates.auto or self.snapshot().status != "ready":
                return False
            if self.blocked_reason(busy_jobs) is not None:
                return False
            return self.install(relaunch=False) == "launched"
        except Exception:
            log.exception("install on exit failed")
            return False

    def blocked_reason(self, busy_jobs: int) -> str | None:
        """An i18n key saying why installing must wait, or None."""
        if not frozen():
            return "upd_err_not_packaged"
        if busy_jobs:
            return "upd_wait_jobs"
        if other_app_processes():
            return "upd_wait_mcp"
        return None

    def install(self, relaunch: bool = True) -> Literal["launched", "manual"]:
        """ "launched": the helper installs once this process exits (close the window now). "manual" (Mac,
        app folder not writable by this account): the disk image was opened for the user to drag the app."""
        st = self.snapshot()
        if st.status != "ready" or not st.installer:
            raise UpdateError("upd_err_not_ready")
        if not IS_WINDOWS and not mac_can_replace():
            subprocess.Popen(["open", st.installer], close_fds=True)  # noqa: S603, S607
            return "manual"
        launch_installer(Path(st.installer), self.folder, relaunch)
        self.launched = True
        log.info("installing update %s (relaunch=%s)", st.release.version if st.release else "?", relaunch)
        return "launched"
