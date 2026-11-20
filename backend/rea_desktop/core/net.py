"""Network behaviour shared by every rea-desktop process (window, worker child, MCP server, CLI).

Python's urllib tries a host's addresses one after another, each with the full timeout. On networks
where IPv6 is advertised but does not work (seen on the project owner's Mac on 20/11/2026: 8 IPv6 addresses
for generativelanguage.googleapis.com, each timing out before the first IPv4 one) a request that curl
finishes in 0.3 s took minutes: "Test connection" looked dead, and the core's model downloads and VLM calls
(urllib, up to 180 s per address) would stall the same way. Trying IPv4 addresses first fixes it without
touching the core; IPv6 addresses are still tried afterwards, and IPv6-only networks are unaffected.
"""

from __future__ import annotations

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
