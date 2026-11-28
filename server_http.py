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
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from mcp.server.transport_security import TransportSecuritySettings

from mcp_server.server import mcp
from web_ui import PAGE


async def health(_request):
    """Health endpoint for hosting platforms."""
    return JSONResponse({
        "status": "ok",
        "server": "atlas-erp-crm",
        "transport": "streamable-http",
        "endpoint": "/mcp",
    })


async def home(_request):
    """Browser UI: MCP playground talking to same-origin /mcp."""
    return HTMLResponse(PAGE)


def build_app():
    # Public hosting: the MCP SDK's DNS-rebind protection rejects unknown
    # Host headers by default (localhost-only). Allow the platform domain
    # while keeping local development hosts working.
    mcp.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "127.0.0.1:*",
            "localhost:*",
            "[::1]:*",
            # No wildcard-subdomain support in the SDK's matcher — exact hosts only.
            "atlas-erp-crm-mcp.onrender.com",
        ],
        allowed_origins=[
            "http://127.0.0.1:*",
            "http://localhost:*",
            "http://[::1]:*",
            "https://atlas-erp-crm-mcp.onrender.com",
            "https://*.onrender.com",
        ],
    )
    app = mcp.streamable_http_app()
    app.routes.append(Route("/", home, methods=["GET"]))
    app.routes.append(Route("/health", health, methods=["GET"]))
    return app


if __name__ == "__main__":
    uvicorn.run(
        build_app(),
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "7860")),
    )
