"""Shared data models for the mock Salesforce / SAP backends.

Kept as plain dataclasses + dicts so the whole project runs on the
standard library (no pydantic / pydantic v2 dependency surprises).
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Account:
    """A customer account — owned by the Salesforce (CRM) side."""

    id: str                       # e.g. "SF-ACC-001"
    name: str
    industry: str
    region: str
    tier: str                     # "strategic" | "enterprise" | "mid-market"
    email_domain: str
    open_cases: int = 0
    csm_notes: str = ""           # customer success manager notes

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Order:
    """A sales order — owned by the SAP (ERP) side."""

    id: str                       # e.g. "SAP-SO-1001"
    account_id: str               # FK to Account.id (cross-system join)
    status: str                   # "open" | "shipped" | "delivered" | "cancelled"
    amount_usd: float
    currency: str = "USD"
    lines: list[dict[str, Any]] = field(default_factory=list)
    delivery_status: str = "not_applicable"  # only meaningful once shipped
    carrier: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Case:
    """A support case — created via the Salesforce side."""

    id: str
    account_id: str
    subject: str
    status: str = "new"           # "new" | "escalated" | "closed"
    priority: str = "normal"      # "low" | "normal" | "high"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
