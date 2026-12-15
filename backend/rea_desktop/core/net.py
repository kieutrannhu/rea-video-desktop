"""Network behaviour shared by every rea-desktop process (window, worker child, MCP server, CLI).

Python's urllib tries a host's addresses one after another, each with the full timeout. On networks
where IPv6 is advertised but does not work (seen on the project owner's Mac on 20/11/2026: 8 IPv6 addresses
for generativelanguage.googleapis.com, each timing out before the first IPv4 one) a request that curl
finishes in 0.3 s took minutes: "Test connection" looked dead, and the core's model downloads and VLM calls
(urllib, up to 180 s per address) would stall the same way. Trying IPv4 addresses first fixes it without
touching the core; IPv6 addresses are still tried afterwards, and IPv6-only networks are unaffected.
"""

from __future__ import annotations

import os
import socket
from typing import Any

_original_getaddrinfo = socket.getaddrinfo
_installed = False


def _ipv4_first(*args: Any, **kwargs: Any) -> list[Any]:
    results = _original_getaddrinfo(*args, **kwargs)
    # stable sort: keeps the resolver's order inside each family
    return sorted(results, key=lambda r: 0 if r[0] == socket.AF_INET else 1)


def prefer_ipv4_first() -> None:
    """Install once per process, as early as possible (cli.main and the analysis child)."""
    global _installed
    if not _installed:
        socket.getaddrinfo = _ipv4_first  # type: ignore[assignment]
        _installed = True


# onnxruntime (used by the core for OCR, stem separation and sound effects) sends usage events to
# mobile.events.data.microsoft.com from every process that creates an inference session, also on macOS and
# with only the CPU provider. Measured on 15/12/2026 (onnxruntime 1.32): one HTTPS connection to an Azure
# address per analysis. The app promises that nothing leaves the computer unless the user turns on a VLM,
# so library telemetry is switched off for this process and every child it starts (children inherit it).
TELEMETRY_OFF = {"ORT_DISABLE_TELEMETRY": "1"}


def disable_library_telemetry() -> None:
    """Call before any library that may phone home is imported (cli.main does it first)."""
    os.environ.update(TELEMETRY_OFF)
