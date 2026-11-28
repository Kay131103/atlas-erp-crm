"""End-to-end test of execution replay.

    .venv\\Scripts\\python.exe scripts\\test_replay.py   (backend on :8100)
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


def wait_terminal(exec_id: str, approve: bool = True, timeout: float = 120) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        ex = api("GET", f"/api/executions/{exec_id}")
        if ex["status"] == "awaiting_approval":
            api("POST", f"/api/executions/{exec_id}/approve" if approve
                else f"/api/executions/{exec_id}/deny")
        if ex["status"] in ("completed", "failed"):
            return ex
        time.sleep(1)
    raise TimeoutError(exec_id)


def step_summary(ex: dict) -> list[tuple]:
    return [(s["seq"], s["server"], s["tool"], s["status"]) for s in ex["steps"]]


def main() -> None:
    agent = api("POST", "/api/agents", {
        "name": "replay-tester", "mode": "supervised",
        "allowed_servers": ["atlas", "github", "files"],
    })

    # 1. Fresh run with an approval-gated write
    src = api("POST", "/api/executions", {
        "agent_id": agent["id"],
        "task": "Check the latest deployment and create a GitHub issue if it failed",
    })
    source = wait_terminal(src["id"])
    print("source:", source["id"], source["status"], "| replay_of:", source.get("replay_of"))
    assert source["status"] == "completed", source["status"]
    assert source.get("replay_of") is None

    # 2. Replay it — recorded outputs, but the write STILL needs approval
    rep = api("POST", f"/api/executions/{src['id']}/replay")
    print("replay started:", rep["id"], "of", rep["replay_of"])
    replayed = wait_terminal(rep["id"])
    print("replayed:", replayed["id"], replayed["status"], "| replay_of:", replayed.get("replay_of"))
    assert replayed["replay_of"] == src["id"]
    assert replayed["status"] == "completed"

    # 3. Step-for-step equivalence with the source
    assert step_summary(replayed) == step_summary(source), (
        step_summary(source), step_summary(replayed))
    latencies = [s["latency_ms"] for s in replayed["steps"]]
    assert all(l == 0 for l in latencies), latencies   # recorded, not live
    print("steps identical:", step_summary(replayed))
    print("latencies all 0 (recorded outputs, no live calls):", latencies)

    # 4. Replay of a replay must be refused
    try:
        api("POST", f"/api/executions/{rep['id']}/replay")
        raise AssertionError("replay of replay should be refused")
    except urllib.error.HTTPError as e:
        print("replay-of-replay refused:", e.code, e.reason)

    # 5. Read-only execution replays without any approval pause
    ro = api("POST", "/api/executions", {
        "agent_id": agent["id"], "task": "Which accounts are at risk on credit?"})
    ro_done = wait_terminal(ro["id"], approve=False)
    assert ro_done["status"] == "completed"
    ro_rep = api("POST", f"/api/executions/{ro_done['id']}/replay")
    ro_replayed = wait_terminal(ro_rep["id"], approve=False)
    assert ro_replayed["status"] == "completed"
    print("read-only replay (no approval needed):", ro_replayed["id"], "completed")

    print("\nALL REPLAY CHECKS PASSED.")


if __name__ == "__main__":
    import urllib.error
    main()
