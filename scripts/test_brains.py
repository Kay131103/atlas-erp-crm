"""Brain adapter tests: availability + graceful fallback to deterministic.

    .venv\\Scripts\\python.exe scripts\\test_brains.py   (backend on :8100)

Runs fully offline: Ollama is NOT installed and GEMINI_API_KEY is unset in
this environment — both LLM brains must fall back and still complete tasks.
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


def wait_terminal(exec_id: str, timeout: float = 120) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        ex = api("GET", f"/api/executions/{exec_id}")
        if ex["status"] == "awaiting_approval":
            api("POST", f"/api/executions/{exec_id}/approve")
        if ex["status"] in ("completed", "failed"):
            return ex
        time.sleep(1)
    raise TimeoutError(exec_id)


def main() -> None:
    brains = api("GET", "/api/brains")
    print("brain health:", brains)
    assert brains["deterministic"] is True

    for name in ("ollama", "gemini"):
        agent = api("POST", "/api/agents", {
            "name": f"agent-{name}", "mode": "supervised",
            "allowed_servers": ["atlas", "github", "files"],
            "brain": name,
        })
        ex = api("POST", "/api/executions", {
            "agent_id": agent["id"],
            "task": "Which accounts are at risk on credit?",
        })
        done = wait_terminal(ex["id"])
        tools = [s["tool"] for s in done["steps"]]
        print(f"brain={name} (unavailable locally) -> fallback used, "
              f"status={done['status']}, tools={tools}")
        assert done["status"] == "completed", done
        assert tools == ["list_at_risk_accounts"], tools

    # deterministic brain still works directly
    agent = api("POST", "/api/agents", {
        "name": "agent-det", "mode": "supervised",
        "allowed_servers": ["atlas"], "brain": "deterministic"})
    ex = api("POST", "/api/executions", {
        "agent_id": agent["id"], "task": "Give me an overview of Helio Foods"})
    done = wait_terminal(ex["id"])
    assert done["status"] == "completed"
    print("deterministic brain: ok")

    print("\nALL BRAIN CHECKS PASSED (fallbacks verified offline).")


if __name__ == "__main__":
    main()
