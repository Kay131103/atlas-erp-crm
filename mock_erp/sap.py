"""Mock SAP adapter.

Simulates the ERP side: sales orders, delivery status, credit limits.
Cross-system key: Order.account_id == Salesforce Account.id.
"""

from __future__ import annotations

from .models import Order

ORDERS: list[Order] = [
    Order(
        id="SAP-SO-1001",
        account_id="SF-ACC-002",
        status="delivered",
        amount_usd=182500.00,
        lines=[
            {"material": "HELIO-SYRUP-20L", "qty": 400, "unit_price": 456.25},
        ],
        delivery_status="delivered",
        carrier="DHL",
    ),
    Order(
        id="SAP-SO-1002",
        account_id="SF-ACC-001",
        status="open",
        amount_usd=96300.00,
        lines=[
            {"material": "NW-PALLET-RACK", "qty": 120, "unit_price": 802.50},
        ],
        delivery_status="scheduled",
        carrier=None,
    ),
    Order(
        id="SAP-SO-1003",
        account_id="SF-ACC-003",
        status="shipped",
        amount_usd=27100.00,
        lines=[
            {"material": "CS-BEARING-40MM", "qty": 1000, "unit_price": 27.10},
        ],
        delivery_status="in_transit",
        carrier="Maersk",
    ),
]

# Mock credit exposure per account (SAP FI-AR style)
CREDIT_EXPOSURE: dict[str, float] = {
    "SF-ACC-001": 88000.00,
    "SF-ACC-002": 40000.00,
    "SF-ACC-003": 150000.00,
}

CREDIT_LIMITS: dict[str, float] = {
    "SF-ACC-001": 150000.00,
    "SF-ACC-002": 250000.00,
    "SF-ACC-003": 150000.00,
}


def list_open_orders(account_id: str | None = None) -> list[Order]:
    orders = [o for o in ORDERS if o.status in ("open", "shipped")]
    if account_id:
        orders = [o for o in orders if o.account_id == account_id]
    return orders


def get_order(order_id: str) -> Order | None:
    return next((o for o in ORDERS if o.id == order_id), None)


def get_delivery_status(order_id: str) -> dict | None:
    order = get_order(order_id)
    if order is None:
        return None
    return {
        "order_id": order.id,
        "delivery_status": order.delivery_status,
        "carrier": order.carrier,
        "order_status": order.status,
    }


def get_credit_summary(account_id: str) -> dict | None:
    if account_id not in CREDIT_LIMITS:
        return None
    used = CREDIT_EXPOSURE[account_id]
    limit = CREDIT_LIMITS[account_id]
    return {
        "account_id": account_id,
        "credit_limit_usd": limit,
        "exposure_usd": used,
        "utilization_pct": round(used / limit * 100, 1),
        "at_risk": used / limit >= 0.85,
    }


def reset() -> None:
    CREDIT_EXPOSURE["SF-ACC-001"] = 88000.00
    CREDIT_EXPOSURE["SF-ACC-002"] = 40000.00
    CREDIT_EXPOSURE["SF-ACC-003"] = 150000.00
