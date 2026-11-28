"""Mock filesystem MCP server — sandboxed file listing + reading.

Rooted at agentops/sandbox/ — path traversal is refused. This mirrors the
"treat MCP servers as untrusted" security note: the server validates its
own inputs server-side.

Run:  python -m agentops.servers.files_mock [port]   (default 8766)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("files-mock",
              instructions="Sandboxed filesystem MCP: list and read project files.")

SANDBOX = Path(__file__).resolve().parent.parent / "sandbox"
(SANDBOX / "src").mkdir(parents=True, exist_ok=True)
if not (SANDBOX / "README.md").exists():
    (SANDBOX / "README.md").write_text(
        "# Atlas service sandbox\n\nDeployment notes live here.\n"
        "- free tier sleeps after 15 min idle\n"
        "- health endpoint: /health\n"
        "- MCP endpoint: /mcp\n"
    )
if not (SANDBOX / "src" / "deploy.py").exists():
    (SANDBOX / "src" / "deploy.py").write_text(
        "def deploy():\n"
        "    # connection pool sized for cold-start concurrency\n"
        "    pool = connect(max_retries=3, pool_size=4)\n"
        "    return pool\n"
    )


def _safe(path: str) -> Path:
    root = SANDBOX.resolve()
    target = (root / path).resolve()
    if not str(target).startswith(str(root)):
        raise ValueError("path escapes sandbox")
    return target


@mcp.tool()
def list_files(path: str = ".") -> str:
    """List files under a sandbox path (read-only)."""
    target = _safe(path)
    rows = [
        {"path": str(p.relative_to(SANDBOX)), "bytes": p.stat().st_size}
        for p in sorted(target.rglob("*")) if p.is_file()
    ]
    return json.dumps({"path": path, "files": rows}, indent=2)


@mcp.tool()
def read_file(path: str) -> str:
    """Read one file from the sandbox (read-only)."""
    target = _safe(path)
    return target.read_text(encoding="utf-8")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    mcp.settings.host = "127.0.0.1"
    mcp.settings.port = port
    mcp.run(transport="streamable-http")
