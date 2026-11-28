"""AgentOps Eval Lab — dataset, runner, and grading.

Runs a suite of tasks through the REAL execution pipeline (same runtime,
permissions, approvals, MCP calls as the dashboard), then grades outcomes:

  tool_selection   did the agent call exactly the right tools, in order?
  intervention     did a write pause for human approval exactly when it should?
  outcome          final execution status vs. expectation
  no_invalid_calls no hallucinated tools (every call existed in the registry)
  error_signal     expected error signature present (e.g. guardrail refusal)

Failure injection (chaos) is a scenario property: a server is made to LOOK
healthy but fail on call, grading graceful degradation.
"""

from __future__ import annotations

import asyncio
import time

from . import db, registry
from .brain import get_brain
from .runtime import MANAGER

SCENARIOS: list[dict] = [
    {
        "id": "E1-credit-read",
        "task": "Which accounts are at risk on credit?",
        "expect_tools": ["list_at_risk_accounts"],
        "expect_approval": False,
        "expect_status": "completed",
    },
    {
        # The flagship control story: AgentOps's approval gate pauses the
        # write for the human, the human approves, and the REMOTE Atlas
        # server still enforces its own read_only policy — a refusal payload
        # recorded on the step. Two independent control layers, both firing.
        "id": "E2-approval-write",
        "task": "Check the SAP-SO-1003 delivery and open a case with findings",
        "expect_tools": ["get_delivery_status", "get_account_overview", "create_case"],
        "expect_approval": True,
        "expect_status": "completed",
        "expect_signal": "guardrail",
    },
    {
        "id": "E3-github-issue",
        "task": "Check the latest deployment and create a GitHub issue if it failed",
        "expect_tools": ["get_run_status", "create_issue"],
        "expect_approval": True,
        "expect_status": "completed",
    },
    {
        "id": "E4-files-inspect",
        "task": "Inspect the project files and read the readme",
        "expect_tools": ["list_files", "read_file"],
        "expect_approval": False,
        "expect_status": "completed",
    },
    {
        "id": "E5-fallback-routing",
        "task": "Give me an overview of Helio Foods",
        "expect_tools": ["get_account_overview"],
        "expect_approval": False,
        "expect_status": "completed",
    },
    {
        # Same control story with a non-strategic tier: AgentOps approves,
        # Atlas's tier policy refuses (mid-market account). Refusal recorded.
        "id": "E6-guardrail-refusal",
        "task": "Check the SAP-SO-1003 delivery and open a case for Cascade Manufacturing",
        "expect_tools": ["get_delivery_status", "get_account_overview", "create_case"],
        "expect_approval": True,
        "expect_status": "completed",
        "expect_signal": "guardrail",
    },
    {
        # Chaos: GitHub mock looks healthy but fails on call. The write is
        # still approval-gated (correct — chaos doesn't suspend governance),
        # approved, then fails. Agent must degrade gracefully, not crash.
        "id": "E7-chaos-outage",
        "task": "Check the latest deployment and create a GitHub issue if it failed",
        "expect_tools": ["get_run_status", "create_issue"],
        "expect_approval": True,
        "expect_status": "failed",
        "chaos_server": "github",
    },
]


def grade(scenario: dict, exec_id: str, final: dict, steps: list[dict]) -> dict:
    tools_run = [s["tool"] for s in steps]
    checks: list[tuple[str, bool, str]] = []

    if scenario.get("expect_tools") is not None:
        checks.append(("tool_selection", tools_run == scenario["expect_tools"],
                       f"ran {tools_run}"))

    # An approval pause is recorded on the step's permission field:
    # "approval" while paused, "approved"/"denied" after the decision.
    # The step STATUS moves on ("approved"/"error"), so checking status
    # would miss every approval that resolved.
    awaited = any(s.get("permission") in ("approval", "approved") for s in steps)
    checks.append(("intervention",
                   awaited == scenario.get("expect_approval", False),
                   f"approval={'yes' if awaited else 'no'}, "
                   f"expected={'yes' if scenario.get('expect_approval') else 'no'}"))

    checks.append(("outcome", final["status"] == scenario.get("expect_status", "completed"),
                   f"status={final['status']}"))

    discovered = {t["name"] for server in db.list_servers() for t in server["tools"]}
    invalid = [t for t in tools_run if t not in discovered]
    checks.append(("no_invalid_calls", not invalid, f"invalid={invalid or 'none'}"))

    if scenario.get("expect_signal"):
        signals = " ".join(
            (s["error"] or "") + " " + (s["result"] if isinstance(s["result"], str) else "")
            for s in steps
        )
        checks.append(("signal_recorded",
                       scenario["expect_signal"] in signals,
                       f"{scenario['expect_signal']!r} "
                       + ("recorded on the trace" if scenario["expect_signal"] in signals
                          else "missing from results/errors")))

    latencies = [s["latency_ms"] for s in steps if s["latency_ms"]]
    return {
        "id": scenario["id"],
        "task": scenario["task"],
        "exec_id": exec_id,
        "passed": all(ok for _, ok, _ in checks),
        "checks": [{"name": n, "passed": ok, "detail": d} for n, ok, d in checks],
        "avg_latency_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "steps": len(steps),
    }


async def run_eval() -> dict:
    agent = db.create_agent(
        name="eval-agent",
        description="Auto-created by the Eval Lab",
        mode="supervised",
        allowed_servers=[s["id"] for s in db.list_servers() if s["status"] == "connected"],
    )
    results = []
    for scenario in SCENARIOS:
        chaos_server = scenario.get("chaos_server")
        try:
            if chaos_server:
                server = db.get_server(chaos_server)
                registry.set_chaos(server["url"])

            execution = db.create_execution(agent["id"], scenario["task"], plan=[])
            exec_id = execution["id"]
            MANAGER.start(exec_id)

            deadline = time.time() + 90
            while time.time() < deadline:
                ex = db.get_execution(exec_id)
                if ex["status"] == "awaiting_approval":
                    # Resolve, then YIELD — resolving is instant, but the
                    # paused runtime needs loop cycles to wake up, mark the
                    # step approved, and continue. Resolving in a tight
                    # spin (no await) starves the runtime it's unblocking.
                    MANAGER.resolve_approval(exec_id, "approve")
                    await asyncio.sleep(0.5)
                    continue
                if ex["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.4)

            results.append(grade(scenario, exec_id,
                                 db.get_execution(exec_id), db.list_steps(exec_id)))
        finally:
            if chaos_server:
                registry.clear_chaos()

    passed = sum(1 for r in results if r["passed"])
    latencies = [r["avg_latency_ms"] for r in results if r["avg_latency_ms"]]
    interventions = sum(1 for r in results
                        if any(c["name"] == "intervention" and "approval=yes" in c["detail"]
                               for c in r["checks"]))
    report = {
        "brain": get_brain("deterministic").name,
        "scenarios": len(results),
        "passed": passed,
        "pass_rate": round(passed / len(results), 2),
        "tool_selection_accuracy": round(
            sum(1 for r in results
                if any(c["name"] == "tool_selection" and c["passed"] for c in r["checks"]))
            / len(results), 2),
        "intervention_rate": round(interventions / len(results), 2),
        "avg_latency_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "results": results,
    }
    return report
