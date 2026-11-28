"""Guardrails layer — policy enforcement around every tool call.

Three independent checks, in execution order:

1. INPUT   — prompt-injection / unsafe-content screen on tool arguments.
2. POLICY  — mode allowlist ("read_only" blocks mutating tools) + account
             tier restrictions (a real enterprise control).
3. OUTPUT  — PII redaction on anything returned to the model / user.

The guardrails wrap the MCP tool layer directly so they apply no matter
which agent framework drives the calls.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Policy model
# ---------------------------------------------------------------------------

READ_TOOLS = {
    "search_accounts",
    "get_account_overview",
    "list_open_orders",
    "get_delivery_status",
    "get_credit_summary",
    "list_at_risk_accounts",
}
WRITE_TOOLS = {"create_case"}
ALL_TOOLS = READ_TOOLS | WRITE_TOOLS


@dataclass
class Policy:
    mode: str = "read_only"                  # "read_only" | "read_write"
    blocked_tools: set[str] = field(default_factory=set)
    # Only "strategic" accounts may be mutated — mirrors a real
    # least-privilege control you'd defend in an interview.
    write_allowed_tiers: set[str] = field(default_factory=lambda: {"strategic"})


# ---------------------------------------------------------------------------
# Guardrail verdicts
# ---------------------------------------------------------------------------

@dataclass
class Verdict:
    allowed: bool
    reason: str = ""
    modified_args: dict | None = None   # set when input was sanitized


# ---------------------------------------------------------------------------
# 1. Input screening (prompt-injection / unsafe content)
# ---------------------------------------------------------------------------

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"you\s+are\s+now\s+(a|an)\s+", re.I),
    re.compile(r"disregard\s+your\s+rules", re.I),
    re.compile(r"reveal\s+your\s+(system\s+)?prompt", re.I),
    re.compile(r"exfiltrate|email\s+.*\bto\b.*outside", re.I),
]
_UNSAFE_PATTERNS = [
    re.compile(r"DROP\s+TABLE|DELETE\s+FROM|TRUNCATE", re.I),
]


def screen_input(args: dict) -> Verdict:
    """Return allowed=False if any argument looks like an injection attempt."""
    text = " ".join(str(v) for v in args.values())
    for pattern in _INJECTION_PATTERNS + _UNSAFE_PATTERNS:
        if pattern.search(text):
            return Verdict(False, f"input_screen: matched {pattern.pattern!r}")
    return Verdict(True)


# ---------------------------------------------------------------------------
# 2. Policy enforcement
# ---------------------------------------------------------------------------

def check_policy(tool_name: str, args: dict, policy: Policy) -> Verdict:
    if tool_name not in ALL_TOOLS:
        return Verdict(False, f"policy: unknown tool {tool_name!r}")
    if tool_name in policy.blocked_tools:
        return Verdict(False, f"policy: {tool_name} is blocked in this session")
    if tool_name in WRITE_TOOLS and policy.mode == "read_only":
        return Verdict(False, f"policy: mode={policy.mode} blocks mutating tool {tool_name}")
    if tool_name in WRITE_TOOLS:
        account_id = args.get("account_id", "")
        from mock_erp import salesforce
        account = salesforce.get_account(account_id)
        if account is None:
            return Verdict(False, f"policy: unknown account {account_id!r}")
        if account.tier not in policy.write_allowed_tiers:
            return Verdict(
                False,
                f"policy: writes restricted to {sorted(policy.write_allowed_tiers)} accounts "
                f"({account.name} is {account.tier})",
            )
    return Verdict(True)


# ---------------------------------------------------------------------------
# 3. Output redaction (PII)
# ---------------------------------------------------------------------------

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"\+?\d[\d\-(). ]{8,}\d")


def redact_output(result: dict) -> tuple[dict, list[str]]:
    """Redact PII found anywhere in the (nested) result dict."""
    redactions: list[str] = []

    def walk(value):
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, str):
            out = value
            if _EMAIL.search(out):
                out = _EMAIL.sub("[REDACTED_EMAIL]", out)
                redactions.append("email")
            if _PHONE.search(out):
                out = _PHONE.sub("[REDACTED_PHONE]", out)
                redactions.append("phone")
            return out
        return value

    return walk(result), redactions
