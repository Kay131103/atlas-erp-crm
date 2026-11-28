"""Tool implementations, separated from MCP plumbing.

The eval harness imports these directly — grading tool *behavior* shouldn't
require booting the server.
"""

from __future__ import annotations

from mock_erp import gateway, salesforce, sap


def search_accounts(query: str) -> dict:
    matches = salesforce.search_accounts(query)
    return {
        "query": query,
        "count": len(matches),
        "accounts": [a.to_dict() for a in matches],
    }


def get_account_overview(account_id: str) -> dict:
    result = gateway.account_overview(account_id)
    if result is None:
        return {"error": "not_found", "account_id": account_id}
    return result


def list_open_orders(account_id: str) -> dict:
    orders = sap.list_open_orders(account_id)
    return {"account_id": account_id, "open_orders": [o.to_dict() for o in orders]}


def get_delivery_status(order_id: str) -> dict:
    status = sap.get_delivery_status(order_id)
    if status is None:
        return {"error": "not_found", "order_id": order_id}
    return status


def get_credit_summary(account_id: str) -> dict:
    credit = sap.get_credit_summary(account_id)
    if credit is None:
        return {"error": "not_found", "account_id": account_id}
    return credit


def list_at_risk_accounts() -> dict:
    rows = gateway.at_risk_accounts()
    return {"count": len(rows), "accounts": rows}


def create_case(account_id: str, subject: str, priority: str = "normal") -> dict:
    case = salesforce.create_case(account_id, subject, priority)
    return {"created": True, "case": case.to_dict()}


HANDLERS = {
    "search_accounts": search_accounts,
    "get_account_overview": get_account_overview,
    "list_open_orders": list_open_orders,
    "get_delivery_status": get_delivery_status,
    "get_credit_summary": get_credit_summary,
    "list_at_risk_accounts": list_at_risk_accounts,
    "create_case": create_case,
}
