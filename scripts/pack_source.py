"""Zip the project's source (tracked files plus new, not-ignored ones) to build it on another machine.

    uv run python scripts/pack_source.py

Output: packaging/dist/rea-desktop-src-<version>.zip. Nothing ignored by git (.venv, build output, models,
secrets such as .env) goes in.
"""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from rea_desktop import __version__  # noqa: E402


def main() -> int:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        timeout=60,
    ).stdout.decode("utf-8")
    files = sorted({f for f in listed.split("\0") if f and (ROOT / f).is_file()})
    out = ROOT / "packaging" / "dist" / f"rea-desktop-src-{__version__}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(ROOT / f, f"rea-desktop/{f}")
    print(f"{len(files)} files -> {out} ({out.stat().st_size / 1e6:.0f} MB)")  # noqa: T201 - dev script
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
