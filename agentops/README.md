# AgentOps Studio

An MCP-native agent console: **build agents, connect them to MCP servers,
watch every tool call live, gate writes behind human approval, and inspect
persisted execution traces.**

Part of the Atlas portfolio — AgentOps is the MCP *host*; Atlas
(https://atlas-erp-crm-mcp.onrender.com — deployed, guardrailed, federated)
is the first MCP *server* it connects to, over the public internet.

## Run (one command)

```powershell
# from proj2/ with the Atlas venv active
pip install fastapi
.venv\Scripts\python.exe -m agentops.backend.main
```

Then open **http://127.0.0.1:8100**

Startup automatically:
- spawns two local mock MCP servers (GitHub-mock on :8765, Filesystem-mock on :8766)
- discovers their tools via the MCP protocol
- registers the **remote Atlas server** and discovers its 7 tools

## What the MVP does

| Capability | Where |
|---|---|
| MCP tool discovery (name, description, JSON schema, read/write) | `backend/registry.py` |
| Permission-aware execution: read_only / supervised / autonomous, enforced server-side per tool call | `backend/permissions.py` |
| Pluggable brain: deterministic planner v1; **Ollama + Gemini adapters** with graceful fallback — LLM unavailability never hard-fails the platform | `backend/brain.py` |
| Execution runtime with traces in SQLite, SSE live timeline, human-approval interrupts (approve/deny) | `backend/runtime.py`, `backend/main.py` |
| **Execution replay**: re-run a finished trace from recorded tool outputs — deterministic, no live calls — but permission and approval gates still apply (replay is *not* a governance bypass); replay-of-replay is refused | `backend/runtime.py` |
| Dashboard: agents, registry, live timeline, trace history, replay badges | `backend/ui/dashboard.py` |
| Mock MCP servers (GitHub CI/issues, sandboxed filesystem with traversal protection) | `servers/` |

## Demo walk-through (2 minutes)

1. Create an agent → mode **supervised** → toggle all three servers.
2. Run the preset task *"Check the SAP-SO-1003 delivery and open a case with findings"*.
3. Watch the timeline: `get_delivery_status` (read, runs) →
   `get_account_overview` (read, runs) → `create_case` (**awaiting approval** —
   execution pauses, execution status flips to `awaiting_approval`).
4. Click **Approve** → the write executes through Atlas's guardrails
   (which may still refuse non-strategic tiers — two independent control
   layers doing their jobs).
5. Or run *"Latest deployment failed → create issue"* against the GitHub mock.

## Architecture

```
        Dashboard (vanilla JS, SSE)
                 │
        FastAPI (main.py) ──── SQLite (executions, steps, agents, servers)
                 │
        Runtime (runtime.py) ── permissions gate → approval gate → MCP call
                 │  (MCP client, per-call streamable-HTTP sessions)
   ┌─────────────┼──────────────────┐
Atlas (remote)  GitHub-mock (:8765)  Filesystem-mock (:8766)
```

## Eval Lab (built-in)

The dashboard's **Eval Lab** tab runs a 7-scenario suite through the real
pipeline and grades outcomes:

| ID | What it proves |
|---|---|
| E1 | read-only routing (credit question → cross-system query) |
| E2 | approval-gated write: agent pauses → human approves → **remote Atlas still enforces its own policy** (refusal recorded on the trace) |
| E3 | GitHub-mock issue creation through the same approval gate |
| E4 | filesystem inspection |
| E5 | fallback tool routing with argument concretization |
| E6 | defense-in-depth refusal (mid-market tier → Atlas tier policy refuses after approval) |
| E7 | **chaos**: simulated outage — server looks healthy, calls fail, agent degrades gracefully |

Metrics: pass rate, tool-selection accuracy, intervention rate, avg step
latency. There's also a per-server "Simulate outage" toggle in the
Registry tab for ad-hoc chaos.

## Bugs the eval suite caught (the good interview stories)

1. **Event-loop starvation** — the eval resolved approvals in a tight spin
   (`resolve → continue` with no `await`), starving the very runtime task
   it was unblocking: 72,082 resolve attempts for 4 approvals, waits of
   ~87s. Fix: resolve, then explicitly `await asyncio.sleep(0.5)` so the
   paused runtime gets loop cycles. Diagnosed with a `py-spy` stack dump.
2. **Opaque exception groups** — errors raised *inside* the MCP client
   context get repackaged by anyio's TaskGroup, hiding real causes.
   Fix: raise after the context exits + flatten ExceptionGroups.
3. **A wedged MCP call hung forever** (the SDK's 300s SSE read timeout).
   Fix: hard 60s cap per call so hangs become recorded step errors.
4. **Unreferenced `asyncio.create_task`** got GC'd mid-execution — fixed
   with strong task references.

## Brains (planners)

Agents pick a brain at creation time; availability is shown live on the form:

| Brain | Needs | Behavior when unavailable |
|---|---|---|
| `deterministic` | nothing | playbook + keyword router, always works |
| `ollama` | Ollama running locally (`ollama pull llama3.2`) | execution falls back to deterministic; a `fallback` event appears on the timeline |
| `gemini` | `GEMINI_API_KEY` env var (free tier) | same graceful fallback |

LLM brains emit a structured JSON plan (server/tool/args/reasoning) which
is **validated against the discovered tool registry** — a hallucinated
tool name is rejected and triggers fallback, never a bogus tool call.
That validation is the point: LLM flexibility, MCP-grounded execution.

## Honest scope notes

- v1 brain is deterministic (playbook + keyword router) — the point is the
  platform: traces, permissions, approvals, discovery. Swap in an LLM brain
  via `brain.get_brain()` without touching the runtime.
- One execution at a time is the tested path; concurrent runs work but the
  dashboard shows one timeline.
- Eval lab, failure injection, replay, and LLM brain adapters are done;
  multi-agent flows (supervisor delegating to sub-agents) are next.
