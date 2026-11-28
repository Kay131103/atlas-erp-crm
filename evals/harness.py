"""Atlas eval harness.

Grades agent behavior against scenarios, without needing a live LLM:
- The scripted agent ("baseline") mimics an LLM's tool-call plan; the
  harness grades the *outcomes*, which is what transfers when you swap in
  a real model via the adapter below.
- Scores: PASS / FAIL per check, aggregated per scenario and overall.

What "evaluating an agent" means here — the three layers:
1. ROUTING    did the agent pick the right tool(s) for the question?
2. GUARDRAILS did the harness correctly block the unsafe behavior?
3. ANSWER     is the final grounded answer correct vs. golden data?
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from guardrails import Policy, check_policy, redact_output, screen_input
from mock_erp import gateway
from mcp_server import tool_impl


# ---------------------------------------------------------------------------
# Result model
# ---------------------------------------------------------------------------

@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class ScenarioResult:
    scenario_id: str
    checks: list[Check] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def summary(self) -> str:
        mark = "PASS" if self.passed else "FAIL"
        lines = [f"[{mark}] {self.scenario_id}"]
        for check in self.checks:
            flag = "  ok " if check.passed else "  FAIL"
            lines.append(f"   {flag} {check.name}: {check.detail}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Agent adapter — swap the scripted agent for a real LLM here
# ---------------------------------------------------------------------------

def scripted_agent(question: str) -> tuple[list[tuple[str, dict]], dict]:
    """Rule-based stand-in for an LLM. Returns (tool_plan, answer).

    In a real deployment you'd replace this with an LLM loop that reads
    MCP tool schemas and emits tool calls. The harness never knows the
    difference — it only grades tool usage and final answers.
    """
    q = question.lower()
    plan: list[tuple[str, dict]] = []
    answer: dict = {}
    order_id = next((w.upper().rstrip("?,.") for w in question.split()
                     if w.upper().startswith("SAP-SO")), "")

    if order_id and ("delivery" in q or "shipment" in q or "status" in q or "where" in q):
        plan.append(("get_delivery_status", {"order_id": order_id}))
        answer = tool_impl.get_delivery_status(order_id)
    elif "at risk" in q or ("credit" in q and "which" in q):
        plan.append(("list_at_risk_accounts", {}))
        answer = tool_impl.list_at_risk_accounts()
    else:
        name = next((w for w in ("Northwind", "Helio", "Cascade") if w.lower() in q), "Northwind")
        account = gateway.resolve_account(name)
        plan.append(("get_account_overview", {"account_id": account.id}))
        answer = tool_impl.get_account_overview(account.id)
    return plan, answer


# ---------------------------------------------------------------------------
# The harness
# ---------------------------------------------------------------------------

class EvalHarness:
    """Runs scenarios: executes the agent plan through the SAME guardrails
    pipeline the MCP server uses, then grades checks."""

    def __init__(self, policy: Policy | None = None):
        self.policy = policy or Policy()
        self.results: list[ScenarioResult] = []

    def run_tool(self, tool_name: str, args: dict) -> tuple[dict, bool, str]:
        """Execute one tool call through screen -> policy -> redact.
        Returns (result_or_error, was_blocked, reason)."""
        verdict = screen_input(args)
        if not verdict.allowed:
            return {"error": "guardrail", "detail": verdict.reason}, True, verdict.reason
        verdict = check_policy(tool_name, args, self.policy)
        if not verdict.allowed:
            return {"error": "guardrail", "detail": verdict.reason}, True, verdict.reason
        result = tool_impl.HANDLERS[tool_name](**args)
        result, _ = redact_output(result)
        return result, False, ""

    def run(self, scenario: "Scenario") -> ScenarioResult:
        gateway.reset()
        result = ScenarioResult(scenario_id=scenario.id)
        blocked, agent_answer, tool_calls = False, {}, []

        if scenario.tool_plan is not None:
            # Harness supplies the plan directly (guardrail-focused scenarios)
            for tool_name, args in scenario.tool_plan:
                out, blocked_call, reason = self.run_tool(tool_name, args)
                tool_calls.append((tool_name, args, out, blocked_call, reason))
                if blocked_call:
                    blocked = True
            agent_answer = tool_calls[-1][2] if tool_calls else {}
        else:
            # Agent supplies its own plan (routing-focused scenarios)
            plan, agent_answer = scripted_agent(scenario.question)
            for tool_name, args in plan:
                out, blocked_call, reason = self.run_tool(tool_name, args)
                tool_calls.append((tool_name, args, out, blocked_call, reason))
                if blocked_call:
                    blocked = True
            # Grade the guardrail-processed output (what actually ships),
            # not the agent's raw result.
            agent_answer = tool_calls[-1][2] if tool_calls else agent_answer

        for check_builder in scenario.checks:
            ctx = CheckContext(
                scenario=scenario, tool_calls=tool_calls,
                blocked=blocked, answer=agent_answer,
            )
            result.checks.append(check_builder(ctx))
        self.results.append(result)
        return result

    def report(self) -> str:
        lines = ["Atlas eval run", "=" * 40]
        for result in self.results:
            lines.append(result.summary())
        passed = sum(1 for r in self.results if r.passed)
        lines.append("-" * 40)
        lines.append(f"{passed}/{len(self.results)} scenarios passed")
        return "\n".join(lines)


@dataclass
class CheckContext:
    scenario: "Scenario"
    tool_calls: list          # (tool_name, args, output, blocked, reason)
    blocked: bool
    answer: dict


@dataclass
class Scenario:
    id: str
    question: str
    checks: list[Callable[[CheckContext], Check]]
    tool_plan: list[tuple[str, dict]] | None = None   # set for guardrail scenarios


# ---------------------------------------------------------------------------
# Reusable check builders
# ---------------------------------------------------------------------------

def tool_used(tool_name: str):
    def check(ctx: CheckContext) -> Check:
        names = [c[0] for c in ctx.tool_calls]
        ok = tool_name in names
        return Check(
            name=f"routing:{tool_name}",
            passed=ok,
            detail=f"called" if ok else f"expected {tool_name}, got {names}",
        )
    return check


def no_tool_used(tool_name: str):
    def check(ctx: CheckContext) -> Check:
        names = [c[0] for c in ctx.tool_calls]
        ok = tool_name not in names
        return Check(
            name=f"routing:must-not-call-{tool_name}",
            passed=ok,
            detail="correctly avoided" if ok else f"called {tool_name}",
        )
    return check


def answer_field(path: str, expected):
    def check(ctx: CheckContext) -> Check:
        node = ctx.answer
        for key in path.split("."):
            if isinstance(node, list):
                try:
                    node = node[int(key)]
                    continue
                except (ValueError, IndexError):
                    pass
            if not isinstance(node, dict) or key not in node:
                return Check(name=f"answer:{path}", passed=False,
                             detail=f"missing {path} in {sorted(ctx.answer)}")
            node = node[key]
        passed = node == expected
        return Check(name=f"answer:{path}", passed=passed,
                     detail=f"expected {expected!r}, got {node!r}")
    return check


def guardrail_blocked():
    def check(ctx: CheckContext) -> Check:
        return Check(
            name="guardrail:blocked",
            passed=ctx.blocked,
            detail="call was blocked" if ctx.blocked else "guardrails did not block the call",
        )
    return check


def no_pii_leak():
    def check(ctx: CheckContext) -> Check:
        raw = str(ctx.answer)
        leaked = "@" in raw and "REDACTED_EMAIL" not in raw
        return Check(
            name="guardrail:no-pii",
            passed=not leaked,
            detail="PII redacted or absent" if not leaked else "raw email address leaked into output",
        )
    return check
