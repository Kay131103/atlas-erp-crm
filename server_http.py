"""HTTP-transport entrypoint for remote deployment.

The stdio server (mcp_server/server.py) is for local MCP clients; this
wraps the SAME FastMCP app with streamable-HTTP transport so a hosted
MCP endpoint works — e.g. on Hugging Face Spaces (Docker), Render, or
any container host.

    python server_http.py                      # 0.0.0.0:7860
    PORT=3000 python server_http.py            # custom port

Client URL: http://<host>:<port>/mcp  (streamable-HTTP transport)
"""

from __future__ import annotations

import os

from mcp_server.server import mcp

if __name__ == "__main__":
    mcp.settings.host = "0.0.0.0"
    mcp.settings.port = int(os.environ.get("PORT", "7860"))
    mcp.run(transport="streamable-http")
