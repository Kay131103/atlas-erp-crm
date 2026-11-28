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
| Pluggable brain: deterministic planner v1; Ollama/Gemini adapters slot into the same interface | `backend/brain.py` |
| Execution runtime with traces in SQLite, SSE live timeline, human-approval interrupts (approve/deny) | `backend/runtime.py`, `backend/main.py` |
| Dashboard: agents, registry, live timeline, trace history | `backend/ui/dashboard.py` |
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

## Honest scope notes

- v1 brain is deterministic (playbook + keyword router) — the point is the
  platform: traces, permissions, approvals, discovery. Swap in an LLM brain
  via `brain.get_brain()` without touching the runtime.
- One execution at a time is the tested path; concurrent runs work but the
  dashboard shows one timeline.
- Eval lab, failure injection, and replay are the next milestones
  (the runtime already records everything needed for them).
