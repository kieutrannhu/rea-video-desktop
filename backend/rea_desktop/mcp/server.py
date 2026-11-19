"""MCP server (stdio). Analysis tools are added in Step 6; see .claude/rules/mcp-server.md."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from rea_desktop import __version__
from rea_desktop.core.info import app_info

# MCP Python SDK 2.x: FastMCP was renamed to MCPServer.
server = MCPServer("rea-desktop", version=__version__)


@server.tool()
def get_app_info() -> dict[str, object]:
    """Return rea-desktop and rea-video versions and the local data folders. Use it to check the
    connection to rea-desktop works."""
    return app_info()


def run_stdio() -> None:
    # stdout belongs to the MCP protocol in stdio mode: never print to it here.
    server.run("stdio")
