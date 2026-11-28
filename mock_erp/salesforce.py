"""Mock Salesforce adapter.

Simulates the slice of a CRM an agent would plausibly touch:
accounts, cases, account notes. Data is in-memory and deterministic.
"""

from __future__ import annotations

from .models import Account, Case

ACCOUNTS: list[Account] = [
    Account(
        id="SF-ACC-001",
        name="Northwind Logistics",
        industry="Logistics",
        region="EMEA",
        tier="strategic",
        email_domain="northwind.example.com",
        open_cases=1,
        csm_notes="Renewal in Q3. Flagged slow invoice payment last cycle.",
    ),
    Account(
        id="SF-ACC-002",
        name="Helio Foods",
        industry="Food & Beverage",
        region="NA",
        tier="enterprise",
        email_domain="heliofoods.example.com",
        open_cases=0,
        csm_notes="Expansion opportunity in APAC; procurement contact is Priya Nair.",
    ),
    Account(
        id="SF-ACC-003",
        name="Cascade Manufacturing",
        industry="Industrial",
        region="NA",
        tier="mid-market",
        email_domain="cascade-mfg.example.com",
        open_cases=2,
        csm_notes="Escalated delivery delays; exec sponsor is unresponsive.",
    ),
]

# Account contacts — deliberately contain PII (emails, phone) so the
# guardrails redaction layer has something real to catch.
CONTACTS: dict[str, list[dict]] = {
    "SF-ACC-001": [{"name": "Dana Whitfield", "email": "dana.whitfield@northwind.example.com", "phone": "+44 20 7946 0231"}],
    "SF-ACC-002": [{"name": "Priya Nair", "email": "priya.nair@heliofoods.example.com", "phone": "+1 408 555 0192"}],
    "SF-ACC-003": [{"name": "Marcus Bell", "email": "marcus.bell@cascade-mfg.example.com", "phone": "+1 503 555 0147"}],
}

_CASES: list[Case] = [
    Case(id="SF-CS-5001", account_id="SF-ACC-001", subject="Invoice disputed for SAP-SO-1002", status="new", priority="high"),
    Case(id="SF-CS-5002", account_id="SF-ACC-003", subject="Late delivery on PO 88231", status="escalated", priority="high"),
    Case(id="SF-CS-5003", account_id="SF-ACC-003", subject="Portal login broken for buyers", status="new", priority="normal"),
]


def search_accounts(query: str) -> list[Account]:
    """Substring search over name / industry / region."""
    q = query.lower()
    return [
        a for a in ACCOUNTS
        if q in a.name.lower() or q in a.industry.lower() or q in a.region.lower()
    ]


def get_account(account_id: str) -> Account | None:
    return next((a for a in ACCOUNTS if a.id == account_id), None)


def list_cases(account_id: str) -> list[Case]:
    return [c for c in _CASES if c.account_id == account_id]


def create_case(account_id: str, subject: str, priority: str = "normal") -> Case:
    account = get_account(account_id)
    if account is None:
        raise KeyError(f"Unknown account: {account_id}")
    case = Case(
        id=f"SF-CS-{5004 + len(_CASES)}",
        account_id=account_id,
        subject=subject,
        priority=priority,
    )
    _CASES.append(case)
    account.open_cases += 1
    return case


def reset() -> None:
    """Restore seed data — used by tests and between eval scenarios."""
    global _CASES
    ACCOUNTS[0].open_cases = 1
    ACCOUNTS[1].open_cases = 0
    ACCOUNTS[2].open_cases = 2
    _CASES = [
        Case(id="SF-CS-5001", account_id="SF-ACC-001", subject="Invoice disputed for SAP-SO-1002", status="new", priority="high"),
        Case(id="SF-CS-5002", account_id="SF-ACC-003", subject="Late delivery on PO 88231", status="escalated", priority="high"),
        Case(id="SF-CS-5003", account_id="SF-ACC-003", subject="Portal login broken for buyers", status="new", priority="normal"),
    ]
