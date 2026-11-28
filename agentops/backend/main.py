"""AgentOps Studio — FastAPI app: API + dashboard UI.

    python -m agentops.backend.main     →  http://127.0.0.1:8100

On startup it spawns the two local mock MCP servers as subprocesses and
seeds the registry (including the deployed Atlas MCP server).
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from pydantic import BaseModel

from . import db, registry
from .brain import brain_health
from .evals import run_eval
from .runtime import MANAGER
from .ui.dashboard import PAGE

ROOT = Path(__file__).resolve().parents[1]

app = FastAPI(title="AgentOps Studio")

_local_servers: list[subprocess.Popen] = []


@app.on_event("startup")
async def startup() -> None:
    db.init_db()
    # Spawn local mock MCP servers (idempotent on ports).
    for module, port in (("agentops.servers.github_mock", 8765),
                         ("agentops.servers.files_mock", 8766)):
        proc = subprocess.Popen(
            [sys.executable, "-m", module, str(port)],
            cwd=str(ROOT.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        _local_servers.append(proc)
    await asyncio.sleep(2.5)  # let them bind
    for seed in registry.SEED_SERVERS:
        try:
            tools = await registry.discover(seed["url"])
            db.upsert_server(seed["id"], seed["name"], seed["url"], tools, "connected")
        except Exception as exc:
            db.upsert_server(seed["id"], seed["name"], seed["url"], [], f"error: {exc}")


@app.on_event("shutdown")
async def shutdown() -> None:
    for proc in _local_servers:
        proc.terminate()


# ---- dashboard ------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def dashboard() -> HTMLResponse:
    return HTMLResponse(PAGE)


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok", "app": "agentops-studio"})


# ---- API -------------------------------------------------------------------

@app.get("/api/servers")
async def api_servers() -> list[dict]:
    servers = db.list_servers()
    for s in servers:
        s["chaos"] = registry.is_chaos(s["url"])
    return servers


class ChaosIn(BaseModel):
    server_id: str


@app.post("/api/chaos")
async def api_chaos(body: ChaosIn) -> dict:
    """Toggle simulated outage: server looks healthy, tool calls fail."""
    server = db.get_server(body.server_id)
    if not server:
        raise HTTPException(404, "unknown server")
    if registry.is_chaos(server["url"]):
        registry.clear_chaos(server["url"])
        return {"server": body.server_id, "chaos": False}
    registry.set_chaos(server["url"])
    return {"server": body.server_id, "chaos": True}


@app.post("/api/evals/run")
async def api_run_evals() -> dict:
    return await run_eval()


@app.post("/api/servers/{server_id}/refresh")
async def api_refresh_server(server_id: str) -> dict:
    server = db.get_server(server_id)
    if not server:
        raise HTTPException(404, "unknown server")
    try:
        tools = await registry.discover(server["url"])
        db.upsert_server(server_id, server["name"], server["url"], tools, "connected")
        return {"ok": True, "tools": len(tools)}
    except Exception as exc:
        db.upsert_server(server_id, server["name"], server["url"], [], f"error: {exc}")
        raise HTTPException(502, f"discovery failed: {exc}")


class AgentIn(BaseModel):
    name: str
    description: str = ""
    mode: str = "supervised"
    allowed_servers: list[str] = []
    brain: str = "deterministic"


@app.post("/api/agents")
async def api_create_agent(agent: AgentIn) -> dict:
    if agent.mode not in ("read_only", "supervised", "autonomous"):
        raise HTTPException(422, "mode must be read_only | supervised | autonomous")
    if agent.brain not in ("deterministic", "ollama", "gemini"):
        raise HTTPException(422, "brain must be deterministic | ollama | gemini")
    return db.create_agent(agent.name, agent.description, agent.mode,
                           agent.allowed_servers, agent.brain)


@app.get("/api/brains")
async def api_brains() -> dict:
    return await brain_health()


@app.get("/api/agents")
async def api_agents() -> list[dict]:
    return db.list_agents()


class ExecutionIn(BaseModel):
    agent_id: str
    task: str


@app.post("/api/executions")
async def api_create_execution(body: ExecutionIn) -> dict:
    agent = db.get_agent(body.agent_id)
    if not agent:
        raise HTTPException(404, "unknown agent")
    execution = db.create_execution(agent["id"], body.task, plan=[])
    MANAGER.start(execution["id"])
    return {"id": execution["id"], "status": "running"}


@app.get("/api/executions")
async def api_executions() -> list[dict]:
    return db.list_executions()


@app.get("/api/executions/{exec_id}")
async def api_execution(exec_id: str) -> dict:
    execution = db.get_execution(exec_id)
    if not execution:
        raise HTTPException(404, "unknown execution")
    return {**execution, "steps": db.list_steps(exec_id)}


@app.post("/api/executions/{exec_id}/replay")
async def api_replay(exec_id: str) -> dict:
    """Replay a finished execution from its recorded trace.

    Tool outputs are substituted from the recording (no live MCP calls);
    permission and approval gates still apply — replay is not a bypass.
    """
    source = db.get_execution(exec_id)
    if not source:
        raise HTTPException(404, "unknown execution")
    if source["status"] not in ("completed", "failed"):
        raise HTTPException(409, "only finished executions can be replayed")
    agent = db.get_agent(source["agent_id"])
    if not agent:
        raise HTTPException(409, "the source execution's agent no longer exists")
    if source.get("replay_of"):
        raise HTTPException(409, "cannot replay a replay")
    execution = db.create_execution(source["agent_id"], source["task"],
                                    plan=[], replay_of=exec_id)
    MANAGER.start(execution["id"], replay_of=exec_id)
    return {"id": execution["id"], "status": "running", "replay_of": exec_id}


@app.post("/api/executions/{exec_id}/approve")
async def api_approve(exec_id: str) -> dict:
    if not MANAGER.resolve_approval(exec_id, "approve"):
        raise HTTPException(409, "no approval pending for this execution")
    return {"ok": True, "decision": "approve"}


@app.post("/api/executions/{exec_id}/deny")
async def api_deny(exec_id: str) -> dict:
    if not MANAGER.resolve_approval(exec_id, "deny"):
        raise HTTPException(409, "no approval pending for this execution")
    return {"ok": True, "decision": "deny"}


@app.get("/api/executions/{exec_id}/events")
async def api_events(exec_id: str):
    """SSE: replay stored steps, then stream live events until the run ends."""
    if not db.get_execution(exec_id):
        raise HTTPException(404, "unknown execution")

    async def gen():
        q = MANAGER.subscribe(exec_id)
        try:
            for step in db.list_steps(exec_id):
                payload = {"type": "step", "seq": step["seq"], "step_id": step["id"],
                           "server": step["server"], "tool": step["tool"],
                           "args": step["args"], "reasoning": step["reasoning"],
                           "status": step["status"], "result": step["result"],
                           "error": step["error"], "latency_ms": step["latency_ms"]}
                yield f"data: {json.dumps(payload)}\n\n"
            execution = db.get_execution(exec_id)
            if execution["status"] in ("completed", "failed"):
                yield f"data: {json.dumps({'type': 'execution', 'status': execution['status']})}\n\n"
                return
            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=300)
                except asyncio.TimeoutError:
                    break
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("type") == "execution" and event.get("status") in ("completed", "failed"):
                    break
        finally:
            MANAGER.unsubscribe(exec_id, q)

    return StreamingResponse(gen(), media_type="text/event-stream")


def main() -> None:
    import uvicorn
    uvicorn.run("agentops.backend.main:app", host="127.0.0.1",
                port=int(os.environ.get("PORT", "8100")))


if __name__ == "__main__":
    main()
