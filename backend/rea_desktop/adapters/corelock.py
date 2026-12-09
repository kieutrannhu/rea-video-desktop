"""One lock around adapter calls that touch the core's module-wide state.

The core keeps the report language in a module global (rea_video.i18n.set_lang). The MCP server runs tools
on several threads at once, so a result read for a 'zh' job could switch the language in the middle of a
review being written for an 'en' job. Holding this lock while set_lang is in effect prevents that.
"""

from __future__ import annotations

import functools
import threading
from collections.abc import Callable

CORE_LOCK = threading.RLock()


def with_core_lock[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        with CORE_LOCK:
            return fn(*args, **kwargs)

    return wrapper
