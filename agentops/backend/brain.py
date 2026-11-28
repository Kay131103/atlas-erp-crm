"""Agent "brains" — pluggable planners that turn a task into tool-call steps.

Interface: Brain.plan(task, available_tools) -> list[Step]

v1 ships DeterministicBrain (zero keys, fully offline, real traces).
The adapter boundary is deliberate: OllamaBrain / GeminiBrain can slot in
without touching the runtime, permissions, traces, or UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Step:
    server: str
    tool: str
    args: dict = field(default_factory=dict)
    reasoning: str = ""


class Brain(Protocol):
    name: str
    async def plan(self, task: str, tools: dict[str, list[dict]]) -> list[Step]: ...


class DeterministicBrain:
    """Keyword playbook planner.

    Playbooks demonstrate REAL multi-step orchestration, including the
    flagship pattern: investigate with reads, then draft a write that
    lands in the human-approval queue.
    """

    name = "deterministic"

    PLAYBOOKS: list[tuple[tuple[str, ...], list[Step]]] = [
        (
            ("at risk", "credit"),
            [
                Step("atlas", "list_at_risk_accounts", {},
                     "Business question about credit risk → the gateway's cross-system "
                     "query (SAP exposure joined with CRM tier/cases) is the right tool."),
            ],
        ),
        (
            ("sap-so", "case"),
            [
                Step("atlas", "get_delivery_status", {},
                     "First establish ground truth on the order's delivery state."),
                Step("atlas", "get_account_overview", {},
                     "Then pull the full account context: credit, open orders, cases."),
                Step("atlas", "create_case", {},
                     "Draft a case with findings — a WRITE, so it must pass the "
                     "human-approval gate before touching Salesforce."),
            ],
        ),
        (
            ("ci", "deployment", "deploy", "build", "issue", "pipeline"),
            [
                Step("github", "get_run_status", {},
                     "Retrieve the latest CI run state from the GitHub MCP."),
                Step("github", "create_issue", {},
                     "Open an issue with the findings — write action, needs approval."),
            ],
        ),
        (
            ("file", "code", "project", "readme", "inspect"),
            [
                Step("files", "list_files", {},
                     "Enumerate the sandbox project files first."),
                Step("files", "read_file", {},
                     "Then read the most relevant file for the task."),
            ],
        ),
    ]

    async def plan(self, task: str, tools: dict[str, list[dict]]) -> list[Step]:
        task_lower = task.lower()

        # 1. Playbook match — multi-step orchestration scenarios.
        best, best_score = None, 0
        for keywords, steps in self.PLAYBOOKS:
            score = sum(1 for k in keywords if k in task_lower)
            if score > best_score:
                best, best_score = steps, score
        if best:
            return [self._concretize(s, task) for s in best]

        # 2. Generic fallback: pick the single tool whose name/description
        #    best matches the task text, then fill arguments the same way
        #    playbooks do.
        step = self._best_single_tool(task_lower, tools)
        return [self._concretize(step, task)] if step else []

    def _concretize(self, step: Step, task: str) -> Step:
        """Fill in arguments from the task text where deterministically possible."""
        args = dict(step.args)
        if step.tool == "get_delivery_status":
            for token in task.replace(",", " ").split():
                if token.upper().startswith("SAP-SO"):
                    args["order_id"] = token.upper().rstrip("?,.")
        elif step.tool == "get_account_overview":
            for name, account_id in (("northwind", "SF-ACC-001"),
                                     ("helio", "SF-ACC-002"),
                                     ("cascade", "SF-ACC-003")):
                if name in task.lower():
                    args["account_id"] = account_id
                    break
            args.setdefault("account_id", "SF-ACC-001")
        elif step.tool == "create_case":
            args.setdefault("account_id", "SF-ACC-001")
            args["subject"] = f"Findings from task: {task[:80]}"
            args.setdefault("priority", "high")
        elif step.tool == "create_issue":
            args["repo"] = "Kay131103/atlas-erp-crm"
            args["title"] = f"Automated findings: {task[:60]}"
            args["body"] = f"Drafted by AgentOps agent from task: {task}"
        elif step.tool == "read_file":
            args.setdefault("path", "README.md")
        elif step.tool == "list_files":
            args.setdefault("path", ".")
        return Step(step.server, step.tool, args, step.reasoning)

    def _best_single_tool(self, task_lower: str, tools: dict[str, list[dict]]) -> Step | None:
        tokens = set(task_lower.split())
        best_name, best_server, best_score = None, None, 0
        for server_id, tool_list in tools.items():
            for tool in tool_list:
                haystack = (tool["name"] + " " + tool["description"]).lower()
                score = sum(1 for tok in tokens if tok in haystack)
                # strongly prefer read tools in the fallback
                if tool["kind"] == "read":
                    score += 1
                if score > best_score:
                    best_name, best_server, best_score = tool["name"], server_id, score
        if not best_name:
            return None
        return Step(best_server, best_name, {},
                    f"Fallback routing: '{best_name}' scored highest keyword overlap "
                    f"with the task.")


def get_brain(name: str = "deterministic") -> Brain:
    brains: dict[str, Brain] = {"deterministic": DeterministicBrain()}
    if name not in brains:
        raise ValueError(f"unknown brain: {name} (available: {sorted(brains)})")
    return brains[name]
