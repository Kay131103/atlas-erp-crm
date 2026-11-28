"""MCP server registry + client wrappers.

AgentOps acts as an MCP *host*: it discovers tools on independently
running MCP servers and invokes them. This module owns the client side.

Discovery/call open a fresh streamable-HTTP connection per operation —
stateless and demo-friendly. Swap for pooled sessions under load.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

# Seed servers. Atlas is the already-deployed ERP/CRM MCP server
# (guardrails + federation) — AgentOps connects to it as a remote host.
ATLAS_URL = os.environ.get(
    "ATLAS_URL", "https://atlas-erp-crm-mcp.onrender.com/mcp"
)
GITHUB_MOCK_URL = os.environ.get("GITHUB_MOCK_URL", "http://127.0.0.1:8765/mcp")
FILES_MOCK_URL = os.environ.get("FILES_MOCK_URL", "http://127.0.0.1:8766/mcp")

SEED_SERVERS = [
    {"id": "atlas", "name": "Atlas ERP-CRM (remote, deployed)", "url": ATLAS_URL},
    {"id": "github", "name": "GitHub Mock (local)", "url": GITHUB_MOCK_URL},
    {"id": "files", "name": "Filesystem Mock (local)", "url": FILES_MOCK_URL},
]

WRITE_HINTS = ("create", "write", "update", "delete", "post", "close", "merge", "approve")


def classify_tool(tool_name: str, description: str) -> str:
    """Heuristic read/write classification — the base for permission gates."""
    name = tool_name.lower()
    if name.startswith(WRITE_HINTS):
        return "write"
    if any(h in description.lower() for h in ("create", "write", "post", "delete", "update")):
        return "write"
    return "read"


def _tool_payload(tool) -> dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description or "",
        "input_schema": tool.inputSchema or {},
        "kind": classify_tool(tool.name, tool.description or ""),
    }


async def discover(url: str) -> list[dict[str, Any]]:
    """List a server's tools (name, description, JSON schema, read/write)."""
    async with streamablehttp_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            response = await session.list_tools()
            return [_tool_payload(t) for t in response.tools]


async def _invoke(url: str, tool_name: str, arguments: dict):
    """One fresh MCP session; returns the raw CallToolResult."""
    async with streamablehttp_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await session.call_tool(tool_name, arguments or {})


def _unwrap_exceptions(exc: "BaseExceptionGroup") -> str:
    """anyio TaskGroups wrap real errors as ExceptionGroups — flatten them."""
    parts = []
    for sub in exc.exceptions:
        parts.append(str(sub) if not isinstance(sub, BaseExceptionGroup)
                     else _unwrap_exceptions(sub))
    return "; ".join(parts)


async def call_tool(url: str, tool_name: str, arguments: dict) -> str:
    """Invoke one tool on a server and return the primary text result.

    Errors are raised AFTER the client contexts exit so anyio doesn't
    repackage them as opaque ExceptionGroups, and the whole call is capped
    at 60s so a wedged transport becomes a recorded step error, not a hang.
    """
    if url in CHAOS["fail_urls"]:
        raise ConnectionError(
            f"simulated outage: MCP server at {url} unavailable (chaos injection)"
        )
    try:
        result = await asyncio.wait_for(
            _invoke(url, tool_name, arguments), timeout=60
        )
    except asyncio.TimeoutError:
        raise RuntimeError(f"MCP call '{tool_name}' timed out after 60s ({url})")
    except BaseExceptionGroup as eg:
        raise RuntimeError(_unwrap_exceptions(eg))
    if result.isError:
        raise RuntimeError(result.content[0].text if result.content else "tool error")
    if result.content and getattr(result.content[0], "text", None):
        return result.content[0].text
    return "tool completed without text output"


# ---- failure injection (chaos) ----------------------------------------------
# Servers here LOOK healthy (discovery succeeds) but their tool calls fail —
# the realistic enterprise failure mode. Used by the Eval Lab.

CHAOS: dict[str, set[str]] = {"fail_urls": set()}


def set_chaos(url: str) -> None:
    CHAOS["fail_urls"].add(url)


def clear_chaos(url: str | None = None) -> None:
    if url is None:
        CHAOS["fail_urls"].clear()
    else:
        CHAOS["fail_urls"].discard(url)


def is_chaos(url: str) -> bool:
    return url in CHAOS["fail_urls"]
