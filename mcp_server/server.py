"""Atlas MCP server.

Exposes the mock Salesforce + SAP estate to any MCP client (Claude
Desktop, Cursor, etc.) as a set of tools. Every tool call passes through
the guardrails layer: input screening -> policy -> output redaction.

Run with an MCP client via stdio:
    uv run mcp_server/server.py            # or: python -m mcp_server.server

The same tool implementations live in `tool_impl.py`, free of MCP
plumbing, so the eval harness can grade them without a running server.
"""

from __future__ import annotations

import json
import logging

from mcp.server.fastmcp import FastMCP

from guardrails import Policy, check_policy, redact_output, screen_input
from mock_erp import gateway, salesforce, sap
from mcp_server import tool_impl

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("atlas-mcp")

mcp = FastMCP(
    "atlas-erp-crm",
    instructions=(
        "Unified read access to mock Salesforce (CRM) and SAP (ERP) data. "
        "All account-level questions: use get_account_overview. "
        "All order/delivery questions: use get_delivery_status or list_open_orders. "
        "Creating cases is restricted by session policy; a refusal message is "
        "normal when the session is read-only."
    ),
)

# Default session policy; swap or extend per-connection in a real deploy.
POLICY = Policy()


def _guarded(tool_name: str, args: dict) -> str:
    """Shared pipeline: screen -> policy -> execute -> redact."""
    verdict = screen_input(args)
    if not verdict.allowed:
        log.warning("BLOCKED input on %s: %s", tool_name, verdict.reason)
        return json.dumps({"error": "guardrail", "detail": verdict.reason})

    verdict = check_policy(tool_name, args, POLICY)
    if not verdict.allowed:
        log.info("BLOCKED policy on %s: %s", tool_name, verdict.reason)
        return json.dumps({"error": "guardrail", "detail": verdict.reason})

    handler = tool_impl.HANDLERS[tool_name]
    result = handler(**args)
    result, redactions = redact_output(result)
    if redactions:
        log.info("Redacted output for %s: %s", tool_name, sorted(set(redactions)))
    return json.dumps(result, indent=2)


@mcp.tool()
def search_accounts(query: str) -> str:
    """Find accounts by name, industry, or region. Returns matching account IDs."""
    return _guarded("search_accounts", {"query": query})


@mcp.tool()
def get_account_overview(account_id: str) -> str:
    """Cross-system account view: CRM profile, contacts (PII-redacted), credit exposure, open orders, cases."""
    return _guarded("get_account_overview", {"account_id": account_id})


@mcp.tool()
def list_open_orders(account_id: str) -> str:
    """List open/shipped sales orders for an account from SAP."""
    return _guarded("list_open_orders", {"account_id": account_id})


@mcp.tool()
def get_delivery_status(order_id: str) -> str:
    """Delivery status, carrier, and order state for one SAP sales order."""
    return _guarded("get_delivery_status", {"order_id": order_id})


@mcp.tool()
def get_credit_summary(account_id: str) -> str:
    """Credit limit, current exposure, and utilization for an account."""
    return _guarded("get_credit_summary", {"account_id": account_id})


@mcp.tool()
def list_at_risk_accounts() -> str:
    """Accounts over 85% credit utilization (cross-system SAP/CRM query)."""
    return _guarded("list_at_risk_accounts", {})


@mcp.tool()
def create_case(account_id: str, subject: str, priority: str = "normal") -> str:
    """Create a support case. Blocked in read_only mode and for non-strategic accounts."""
    return _guarded("create_case", {"account_id": account_id, "subject": subject, "priority": priority})


if __name__ == "__main__":
    mcp.run()  # stdio transport by default
