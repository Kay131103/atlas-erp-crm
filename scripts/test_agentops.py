"""End-to-end test of the AgentOps MVP: agent -> execution -> approval -> trace.

    .venv\\Scripts\\python.exe scripts\\test_agentops.py
    (backend must be running on 127.0.0.1:8100)
"""

import json
import time
import urllib.request

BASE = "http://127.0.0.1:8100"


def api(method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def wait_status(exec_id: str, statuses: set[str], timeout: float = 60) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        execution = api("GET", f"/api/executions/{exec_id}")
        if execution["status"] in statuses:
            return execution
        time.sleep(1.5)
    raise TimeoutError(f"execution {exec_id} did not reach {statuses}")


def show(execution: dict) -> None:
    print(f"execution {execution['id']} status={execution['status']}")
    for step in execution["steps"]:
        line = f"  {step['seq']}. {step['server']}/{step['tool']} -> {step['status']}"
        if step["latency_ms"] is not None:
            line += f" ({step['latency_ms']} ms)"
        print(line)
        if step["error"]:
            print(f"      error: {step['error'][:90]}")


def main() -> None:
    servers = api("GET", "/api/servers")
    print("servers:", [(s["id"], s["status"], len(s["tools"])) for s in servers])

    agent = api("POST", "/api/agents", {
        "name": "ops-investigator",
        "mode": "supervised",
        "allowed_servers": ["atlas", "github", "files"],
    })
    print("agent:", agent["id"], agent["mode"])

    # Scenario 1: approval-gated write (Atlas)
    execution = api("POST", "/api/executions", {
        "agent_id": agent["id"],
        "task": "Check the SAP-SO-1003 delivery and open a case with findings",
    })
    exec_id = execution["id"]
    paused = wait_status(exec_id, {"awaiting_approval", "completed", "failed"})
    show(paused)
    if paused["status"] == "awaiting_approval":
        print(">>> approving human-in-the-loop write…")
        api("POST", f"/api/executions/{exec_id}/approve")
        done = wait_status(exec_id, {"completed", "failed"}, timeout=120)
        show(done)

    # Scenario 2: read-only business question (Atlas)
    execution = api("POST", "/api/executions", {
        "agent_id": agent["id"],
        "task": "Which accounts are at risk on credit?",
    })
    done = wait_status(execution["id"], {"completed", "failed"}, timeout=120)
    show(done)

    # Scenario 3: GitHub mock with approval gate
    execution = api("POST", "/api/executions", {
        "agent_id": agent["id"],
        "task": "Check the latest deployment and create a GitHub issue if it failed",
    })
    paused = wait_status(execution["id"], {"awaiting_approval", "completed", "failed"}, timeout=120)
    show(paused)
    if paused["status"] == "awaiting_approval":
        print(">>> denying this one — permission flow check")
        api("POST", f"/api/executions/{execution['id']}/deny")
        done = wait_status(execution["id"], {"completed", "failed"}, timeout=120)
        show(done)

    print("\nALL SCENARIOS RAN.")


if __name__ == "__main__":
    main()
