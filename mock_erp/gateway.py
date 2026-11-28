"""Unified data gateway — the "federation" layer.

Demonstrates the classic integration insight: the agent shouldn't need to
know *which* backend owns which entity. The gateway resolves entities
across systems and joins them on a shared key (account_id).
"""

from __future__ import annotations

from . import salesforce, sap
from .models import Account


def resolve_account(query_or_id: str) -> Account | None:
    """Resolve by exact ID first, then fuzzy name search."""
    if query_or_id.startswith("SF-ACC-"):
        return salesforce.get_account(query_or_id)
    matches = salesforce.search_accounts(query_or_id)
    return matches[0] if len(matches) == 1 else None


def account_overview(account_id: str) -> dict | None:
    """Cross-system join: CRM profile + ERP financials + open orders."""
    account = salesforce.get_account(account_id)
    if account is None:
        return None
    credit = sap.get_credit_summary(account_id)
    open_orders = sap.list_open_orders(account_id)
    cases = salesforce.list_cases(account_id)
    return {
        "account": account.to_dict(),
        "contacts": salesforce.CONTACTS.get(account_id, []),
        "credit": credit,
        "open_orders": [o.to_dict() for o in open_orders],
        "cases": [c.to_dict() for c in cases],
        "systems_queried": ["salesforce", "sap"],
    }


def order_overview(order_id: str) -> dict | None:
    """Order + the owning account, joined across systems."""
    order = sap.get_order(order_id)
    if order is None:
        return None
    account = salesforce.get_account(order.account_id)
    return {
        "order": order.to_dict(),
        "account": account.to_dict() if account else None,
        "systems_queried": ["sap", "salesforce"],
    }


def at_risk_accounts() -> list[dict]:
    """Business-style query: accounts over 85% credit utilization."""
    results = []
    for account in salesforce.ACCOUNTS:
        credit = sap.get_credit_summary(account.id)
        if credit and credit["at_risk"]:
            results.append({
                "account_id": account.id,
                "name": account.name,
                "tier": account.tier,
                "credit_utilization_pct": credit["utilization_pct"],
                "open_cases": account.open_cases,
            })
    return results


def reset() -> None:
    salesforce.reset()
    sap.reset()
