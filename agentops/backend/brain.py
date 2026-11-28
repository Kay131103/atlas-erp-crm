"""Agent "brains" — pluggable planners that turn a task into tool-call steps.

Interface: Brain.plan(task, available_tools) -> list[Step]

v1 ships DeterministicBrain (zero keys, fully offline, real traces).
The adapter boundary is deliberate: OllamaBrain / GeminiBrain can slot in
without touching the runtime, permissions, traces, or UI.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Protocol

import httpx


@dataclass
class Step:
    server: str
    tool: str
    args: dict = field(default_factory=dict)
    reasoning: str = ""


class Brain(Protocol):
    name: str
    async def plan(self, task: str, tools: dict[str, list[dict]]) -> list[Step]: ...


PLAN_PROMPT = """You are an agent planner. Choose MCP tool calls to accomplish the task.

Available tools (server | tool | kind | args schema):
{tools}

Task: {task}

Respond with ONLY a JSON array (no prose, no markdown fences):
[
  {{"server": "<server id>", "tool": "<tool name>", "args": {{}}, "reasoning": "<one sentence>"}}
]

Rules:
- Prefer read tools first; writes (kind=write) come last.
- Fill args from the task text where possible.
- 1-4 steps maximum."""


class LLMPlanError(Exception):
    """Raised when an LLM brain can't produce a valid plan."""


def _parse_plan(raw: str, tools: dict[str, list[dict]]) -> list[Step]:
    """Parse an LLM's JSON plan; validate every tool exists."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.split("\n", 1)[-1] if text.lower().startswith("json\n") else text
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1:
        raise LLMPlanError(f"no JSON array in model output: {raw[:120]!r}")
    try:
        items = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise LLMPlanError(f"unparseable plan JSON: {exc}") from exc
    steps = []
    for item in items:
        server, tool = item.get("server"), item.get("tool")
        known = any(t["name"] == tool for t in tools.get(server, []))
        if not known:
            raise LLMPlanError(f"hallucinated tool: {server}/{tool}")
        steps.append(Step(server, tool, item.get("args") or {},
                          item.get("reasoning") or ""))
    if not steps:
        raise LLMPlanError("empty plan")
    return steps


class OllamaBrain:
    """Local LLM planner via Ollama (free, private). Requires `ollama` running."""

    name = "ollama"

    def __init__(self, model: str = "llama3.2",
                 base_url: str = "http://127.0.0.1:11434"):
        self.model, self.base_url = model, base_url

    async def plan(self, task: str, tools: dict[str, list[dict]]) -> list[Step]:
        tool_lines = "\n".join(
            f"{sid} | {t['name']} | {t['kind']} | {json.dumps(t['input_schema'])}"
            for sid, tl in tools.items() for t in tl
        )
        prompt = PLAN_PROMPT.format(tools=tool_lines or "(none)", task=task)
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(f"{self.base_url}/api/generate", json={
                "model": self.model, "prompt": prompt, "stream": False,
            })
            resp.raise_for_status()
            raw = resp.json().get("response", "")
        return _parse_plan(raw, tools)


class GeminiBrain:
    """Gemini free-tier planner. Requires GEMINI_API_KEY in the environment."""

    name = "gemini"
    MODEL = "gemini-2.0-flash"
    URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"{MODEL}:generateContent")

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def plan(self, task: str, tools: dict[str, list[dict]]) -> list[Step]:
        tool_lines = "\n".join(
            f"{sid} | {t['name']} | {t['kind']} | {json.dumps(t['input_schema'])}"
            for sid, tl in tools.items() for t in tl
        )
        prompt = PLAN_PROMPT.format(tools=tool_lines or "(none)", task=task)
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{self.URL}?key={self.api_key}",
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            resp.raise_for_status()
            parts = resp.json()["candidates"][0]["content"]["parts"]
            raw = "".join(p.get("text", "") for p in parts)
        return _parse_plan(raw, tools)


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
    """Build a brain by name. LLM brains fall back to deterministic when
    their backing service is unavailable — the platform never hard-fails
    because a model is offline."""
    if name == "deterministic":
        return DeterministicBrain()
    if name == "ollama":
        return OllamaBrain(model=os.environ.get("OLLAMA_MODEL", "llama3.2"))
    if name == "gemini":
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise ValueError("GEMINI_API_KEY not set — falling back")
        return GeminiBrain(key)
    raise ValueError(f"unknown brain: {name} (available: deterministic, ollama, gemini)")


async def brain_health() -> dict:
    """Which brains are actually usable right now?"""
    out = {"deterministic": True, "ollama": False, "gemini": False}
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get("http://127.0.0.1:11434/api/tags")
            out["ollama"] = resp.status_code == 200
    except Exception:
        pass
    out["gemini"] = bool(os.environ.get("GEMINI_API_KEY"))
    return out
