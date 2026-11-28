"""Execution runtime — runs agent plans with permissions, approvals, traces, SSE.

The loop per step:
  1. permission gate  → allow | require-approval | block
  2. approval gate    → pause execution until POST /approve (or /deny)
  3. invoke MCP tool  → record latency + result
  4. emit SSE event   → dashboard timeline updates live

Every transition is persisted to SQLite first, then emitted, so traces
survive restarts and the timeline is replayable.
"""

from __future__ import annotations

import asyncio
import json

from . import db
from .brain import Step, get_brain
from .permissions import AgentPermissions
from .registry import call_tool


class ExecutionManager:
    def __init__(self) -> None:
        self._queues: dict[str, list[asyncio.Queue]] = {}
        self._approval_events: dict[str, asyncio.Event] = {}
        self._decisions: dict[str, str] = {}   # exec_id -> "approve"|"deny"
        self._tasks: dict[str, asyncio.Task] = {}   # strong refs — unreferenced tasks get GC'd

    # ---- task lifecycle ----------------------------------------------------

    def start(self, exec_id: str, replay_of: str | None = None) -> asyncio.Task:
        task = asyncio.create_task(self.run(exec_id, replay_of))
        self._tasks[exec_id] = task
        task.add_done_callback(lambda _t, _id=exec_id: self._tasks.pop(_id, None))
        return task

    # ---- SSE plumbing ------------------------------------------------------

    def subscribe(self, exec_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._queues.setdefault(exec_id, []).append(q)
        return q

    def unsubscribe(self, exec_id: str, q: asyncio.Queue) -> None:
        if exec_id in self._queues and q in self._queues[exec_id]:
            self._queues[exec_id].remove(q)

    async def _emit(self, exec_id: str, event: dict) -> None:
        for q in self._queues.get(exec_id, []):
            await q.put(event)

    # ---- approvals ---------------------------------------------------------

    def _log(self, msg: str) -> None:
        import sys
        print(f"[runtime] {msg}", file=sys.stderr, flush=True)

    async def wait_approval(self, exec_id: str) -> str:
        import time
        started = time.time()
        self._log(f"APPROVAL WAIT start exec={exec_id}")
        event = asyncio.Event()
        self._approval_events[exec_id] = event
        try:
            await event.wait()
        finally:
            self._approval_events.pop(exec_id, None)
        self._log(f"APPROVAL RESOLVED exec={exec_id} after {time.time() - started:.1f}s")
        return self._decisions.pop(exec_id, "deny")

    def resolve_approval(self, exec_id: str, decision: str) -> bool:
        event = self._approval_events.get(exec_id)
        self._log(f"RESOLVE ATTEMPT exec={exec_id} event_registered={event is not None}")
        if event is None:
            return False
        self._decisions[exec_id] = decision
        event.set()
        return True

    # ---- the loop ----------------------------------------------------------

    async def run(self, exec_id: str, replay_of: str | None = None) -> None:
        execution = db.get_execution(exec_id)
        agent = db.get_agent(execution["agent_id"])
        permissions = AgentPermissions(
            mode=agent["mode"], allowed_servers=agent["allowed_servers"]
        )
        try:
            brain = get_brain(agent.get("brain") or "deterministic")
        except ValueError as exc:   # e.g. GEMINI_API_KEY missing — never hard-fail
            self._log(f"brain unavailable ({exc}); using deterministic")
            brain = get_brain("deterministic")

        # Discover tools across the agent's servers.
        available: dict[str, list[dict]] = {}
        for server in db.list_servers():
            if server["status"] == "connected":
                available[server["id"]] = server["tools"]

        if replay_of:
            # REPLAY: the plan and every tool output come from the recorded
            # trace — deterministic, no live MCP calls. Permission and
            # approval gates still apply: replay is not a governance bypass.
            source_steps = db.list_steps(replay_of)
            plan = [Step(s["server"], s["tool"], dict(s["args"]),
                         "[replay] " + (s["reasoning"] or "recorded step"))
                    for s in source_steps]
        else:
            try:
                plan = await brain.plan(execution["task"], available)
            except Exception as exc:
                # LLM brains never hard-fail the platform: fall back to the
                # deterministic planner and say so on the timeline.
                if brain.name == "deterministic":
                    db.update_execution(exec_id, status="failed", finished_at=db.now())
                    await self._emit(exec_id, {"type": "execution", "status": "failed",
                                               "detail": f"planning failed: {exc}"})
                    return
                fallback_detail = (f"brain '{brain.name}' failed ({str(exc)[:120]}) — "
                                   "falling back to deterministic planner")
                self._log(fallback_detail + f" exec={exec_id}")
                await self._emit(exec_id, {"type": "step", "seq": -1, "status": "fallback",
                                           "detail": fallback_detail})
                try:
                    plan = await get_brain("deterministic").plan(execution["task"], available)
                except Exception as exc2:
                    db.update_execution(exec_id, status="failed", finished_at=db.now())
                    await self._emit(exec_id, {"type": "execution", "status": "failed",
                                               "detail": f"fallback planning failed: {exc2}"})
                    return

        db.update_execution(exec_id, plan=[step.__dict__ for step in plan])
        await self._emit(exec_id, {"type": "execution", "status": "running",
                                   "plan": [s.__dict__ for s in plan],
                                   "replay_of": replay_of})

        try:
            await self._run_steps(exec_id, plan, permissions,
                                  replay_of=replay_of, source_steps=(
                                      source_steps if replay_of else None))
        finally:
            # Always finalize — a post-processing crash must never leave an
            # execution stuck in 'running'.
            final = db.get_execution(exec_id)
            steps = db.list_steps(exec_id)
            failed = any(s["status"] == "error" for s in steps)
            status = "failed" if failed else "completed"
            db.update_execution(exec_id, status=status, finished_at=db.now())
            await self._emit(exec_id, {"type": "execution", "status": status})

    async def _run_steps(self, exec_id: str, plan, permissions: AgentPermissions,
                         replay_of: str | None = None,
                         source_steps: list[dict] | None = None) -> None:
        for seq, step in enumerate(plan):
            server = db.get_server(step.server)
            tool = next((t for t in server["tools"] if t["name"] == step.tool), None) if server else None
            kind = tool["kind"] if tool else "read"

            step_id = db.add_step(exec_id, seq, step.server, step.tool,
                                  step.args, step.reasoning, permission="checking")
            await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                       "server": step.server, "tool": step.tool,
                                       "args": step.args, "reasoning": step.reasoning,
                                       "status": "checking"})

            # 1. Permission gate
            verdict = permissions.check(step.server, kind, step.tool)
            if verdict.action == "block":
                db.update_step(step_id, permission="blocked", status="blocked",
                               error=verdict.reason)
                await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                           "status": "blocked", "detail": verdict.reason})
                continue

            # 2. Approval gate
            if verdict.action == "approve":
                db.update_step(step_id, permission="approval", status="awaiting_approval")
                await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                           "status": "awaiting_approval",
                                           "detail": verdict.reason})
                db.update_execution(exec_id, status="awaiting_approval")
                await self._emit(exec_id, {"type": "execution", "status": "awaiting_approval"})
                decision = await self.wait_approval(exec_id)
                if decision == "deny":
                    db.update_step(step_id, status="denied", error="human denied the action")
                    db.update_execution(exec_id, status="running")
                    await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                               "status": "denied"})
                    db.update_execution(exec_id, status="running")
                    continue
                db.update_step(step_id, permission="approved", status="approved")
                db.update_execution(exec_id, status="running")
                await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                           "status": "approved"})

            # 3. Invoke the MCP tool — or, in replay, substitute the
            # recorded output from the source trace (no live calls).
            db.update_step(step_id, status="running")
            await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                       "status": "running"})
            started = db.now()
            try:
                if replay_of:
                    source = source_steps[seq]
                    if source["status"] == "success":
                        latency = 0
                        db.update_step(step_id, status="success",
                                       result_json=source["result"], latency_ms=0)
                        await self._emit(exec_id, {"type": "step", "seq": seq,
                                                   "step_id": step_id, "status": "success",
                                                   "result": source["result"],
                                                   "replayed": True})
                    else:
                        latency = 0
                        db.update_step(step_id, status="error",
                                       error=source["error"], latency_ms=0)
                        await self._emit(exec_id, {"type": "step", "seq": seq,
                                                   "step_id": step_id, "status": "error",
                                                   "error": source["error"],
                                                   "replayed": True})
                else:
                    result = await call_tool(server["url"], step.tool, step.args)
                    latency = int((db.now() - started) * 1000)
                    db.update_step(step_id, status="success", result_json=result,
                                   latency_ms=latency)
                    await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                               "status": "success", "result": result,
                                               "latency_ms": latency})
            except Exception as exc:
                latency = int((db.now() - started) * 1000)
                db.update_step(step_id, status="error", error=str(exc), latency_ms=latency)
                await self._emit(exec_id, {"type": "step", "seq": seq, "step_id": step_id,
                                           "status": "error", "error": str(exc),
                                           "latency_ms": latency})


MANAGER = ExecutionManager()
