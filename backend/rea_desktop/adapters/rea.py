"""Wrapper around the rea-video core. Analysis calls are added in Step 6."""

from __future__ import annotations

# Commit of vendor/rea-video; keep in sync with vendor/UPSTREAM.md.
CORE_COMMIT = "ac470773188574833b839be17abee6162201ddf9"


def core_info() -> dict[str, str]:
    import rea_video

    return {"package_version": rea_video.__version__, "commit": CORE_COMMIT[:7]}
