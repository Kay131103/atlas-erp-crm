# Setup & Running

## Prerequisites

- Python 3.12 (tested on 3.12.0, Windows). Any 3.11+ should work.
- No accounts, no API keys, no network access needed. All data is in-memory and deterministic.

## Install

PowerShell (Windows):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

`requirements.txt` pins `mcp>=1.2.0,<2` deliberately — the MCP SDK 2.x
renamed `FastMCP` to `MCPServer` and changed other APIs (see the SDK
migration guide). If you upgrade to 2.x, see [Roadmap → MCP SDK 2.x](roadmap.md).

## Run the three entry points

### 1. Eval suite (no MCP client needed)

```powershell
python demo.py
```

Expected tail of output:

```
----------------------------------------
7/7 scenarios passed
```

### 2. Unit tests

```powershell
python -m pytest tests/ -q
```

Expected: `15 passed`.

### 3. MCP server

**Hosted (public URL, no local run needed):**

Live at **https://atlas-erp-crm-mcp.onrender.com** — health check at
`/`, MCP streamable-HTTP endpoint at `/mcp`.

- **Cursor / HTTP-capable clients:** add
  `https://atlas-erp-crm-mcp.onrender.com/mcp` as a remote server.
- **Claude Desktop:** Settings → Connectors → add the same URL.
- **Any client:** `npx mcp-remote https://atlas-erp-crm-mcp.onrender.com/mcp`

Note (free tier): spins down after ~15 min idle; first request after
that cold-starts in up to ~50s.

**Local stdio** — the server is not run interactively; an MCP client
launches it as a subprocess and speaks MCP over stdin/stdout.

**Claude Desktop** — add to `%APPDATA%\Claude\claude_desktop_config.json`
(adjust the paths to your checkout):

```json
{
  "mcpServers": {
    "atlas-erp-crm": {
      "command": "C:\\Users\\<you>\\...\\proj2\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\<you>\\...\\proj2\\mcp_server\\server.py"]
    }
  }
}
```

**Cursor / other clients** — same shape: command = the venv python,
args = `mcp_server/server.py`.

Once connected you'll see 7 tools (`search_accounts`,
`get_account_overview`, `list_open_orders`, `get_delivery_status`,
`get_credit_summary`, `list_at_risk_accounts`, `create_case`).

Note: with the default `read_only` policy, `create_case` always returns
a guardrail refusal — that is *correct behavior*, not a bug. Set
`POLICY = Policy(mode="read_write")` in `server.py` to allow strategic-tier
writes.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ModuleNotFoundError: No module named 'mcp.server.fastmcp'` | MCP SDK 2.x got installed. `pip install "mcp>=1.2.0,<2"` |
| `ModuleNotFoundError: No module named 'mock_erp'` (running from inside `mcp_server/` or `evals/`) | Run from the project root, or activate the venv from the root — imports are rooted there |
| `python` opens the Microsoft Store | Python not on PATH; install from python.org and re-check "Add to PATH" |
| Claude Desktop doesn't show tools | Use the *venv* python (not system python) in `command`; check Claude Desktop logs; the server prints MCP traffic on stdio only |
| `guardrail` errors in tool results | Working as intended — see [Guardrails Guide](guardrails.md) for the exact reason strings |

## What "free" means here

Everything runs locally on the standard library + `mcp` + `pytest`.
The [Roadmap](roadmap.md) covers the free upgrades that *do* need
signups (Salesforce Developer Edition org, SAP BTP free tier) — none of
them are required to run or demo this project.
