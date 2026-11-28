"""HTTP-transport entrypoint for remote deployment.

The stdio server (mcp_server/server.py) is for local MCP clients; this
wraps the SAME FastMCP app with streamable-HTTP transport so a hosted
MCP endpoint works — e.g. on Render (Blueprint: render.yaml), or any
container host via the Dockerfile.

    python server_http.py                      # 0.0.0.0:7860
    PORT=3000 python server_http.py            # custom port (Render sets this)

Endpoints:
    GET  /      health check (host pings this)
    POST /mcp   streamable-HTTP MCP transport
"""

from __future__ import annotations

import os

import uvicorn
from starlette.responses import JSONResponse
from starlette.routing import Route

from mcp_server.server import mcp


async def health(_request):
    """Root health endpoint for hosting platforms."""
    return JSONResponse({
        "status": "ok",
        "server": "atlas-erp-crm",
        "transport": "streamable-http",
        "endpoint": "/mcp",
    })


def build_app():
    app = mcp.streamable_http_app()
    app.routes.append(Route("/", health, methods=["GET"]))
    return app


if __name__ == "__main__":
    uvicorn.run(
        build_app(),
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "7860")),
    )
