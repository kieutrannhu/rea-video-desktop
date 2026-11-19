"""Runtime patches for known rea-video bugs (rules: upstream-rea-video.md, list: vendor/PATCHES.md).

Each patch checks the original function's signature first and fails loudly if the core changed.
The first patch (chunked frame extraction) is implemented in Step 6.
"""

from __future__ import annotations

_applied = False


def apply_patches() -> None:
    """Apply all patches once, in the worker process, before calling the core."""
    global _applied
    if _applied:
        return
    _applied = True
