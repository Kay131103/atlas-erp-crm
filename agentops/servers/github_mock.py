"""Mock GitHub MCP server — CI runs + issue creation.

Run:  python -m agentops.servers.github_mock [port]   (default 8765)
"""

from __future__ import annotations

import sys

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("github-mock",
              instructions="Mock GitHub MCP: CI run status and issue creation.")

RUNS = {
    "latest": {
        "run_id": "gh-run-4411",
        "workflow": "ci.yml",
        "status": "failed",
        "conclusion": "failure",
        "failed_step": "integration-tests",
        "log_excerpt": "sqlalchemy.exc.OperationalError: (sqlite3.OperationalError) "
                       "database is locked — connection pool exhausted",
        "commit": "d57f5b3",
    },
}


@mcp.tool()
def get_run_status(run_id: str = "latest") -> str:
    """Status, conclusion, and failure metadata for a CI run (read-only)."""
    run = RUNS.get(run_id, RUNS["latest"])
    import json
    return json.dumps(run, indent=2)


@mcp.tool()
def create_issue(repo: str, title: str, body: str) -> str:
    """Create a GitHub issue in a repo (write — approval-gated in AgentOps)."""
    issue_number = 700 + sum(len(title) + len(body) for _ in [0]) % 50
    import json
    return json.dumps({
        "created": True,
        "repo": repo,
        "issue_number": issue_number,
        "title": title,
        "url": f"https://github.example.com/{repo}/issues/{issue_number}",
    }, indent=2)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    mcp.settings.host = "127.0.0.1"
    mcp.settings.port = port
    mcp.run(transport="streamable-http")
