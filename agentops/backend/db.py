"""SQLite persistence for AgentOps Studio — executions, steps, agents, servers.

Stdlib sqlite3, JSON columns for flexible payloads.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "agentops.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS servers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    transport TEXT NOT NULL DEFAULT 'streamable-http',
    tools_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'unknown',
    last_checked REAL
);
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'supervised',
    allowed_servers TEXT NOT NULL DEFAULT '[]',
    brain TEXT NOT NULL DEFAULT 'deterministic',
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS executions (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    task TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    started_at REAL NOT NULL,
    finished_at REAL,
    plan_json TEXT NOT NULL DEFAULT '[]',
    replay_of TEXT
);
CREATE TABLE IF NOT EXISTS steps (
    id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    server TEXT NOT NULL,
    tool TEXT NOT NULL,
    args_json TEXT NOT NULL DEFAULT '{}',
    reasoning TEXT NOT NULL DEFAULT '',
    permission TEXT NOT NULL DEFAULT 'allowed',
    status TEXT NOT NULL DEFAULT 'pending',
    result_json TEXT,
    error TEXT,
    latency_ms INTEGER
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(_SCHEMA)
        _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """Lightweight column migrations for evolving the local dev DB."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(executions)")]
    if "replay_of" not in cols:
        conn.execute("ALTER TABLE executions ADD COLUMN replay_of TEXT")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agents)")]
    if "brain" not in cols:
        conn.execute("ALTER TABLE agents ADD COLUMN brain TEXT NOT NULL DEFAULT 'deterministic'")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> float:
    return time.time()


# ---- servers ---------------------------------------------------------------

def upsert_server(server_id: str, name: str, url: str, tools: list, status: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO servers (id, name, url, tools_json, status, last_checked) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, url=excluded.url, "
            "tools_json=excluded.tools_json, status=excluded.status, last_checked=excluded.last_checked",
            (server_id, name, url, json.dumps(tools), status, now()),
        )


def list_servers() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM servers ORDER BY id").fetchall()
    return [
        {**dict(r), "tools": json.loads(r["tools_json"])}
        for r in rows
    ]


def get_server(server_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM servers WHERE id = ?", (server_id,)).fetchone()
    if row is None:
        return None
    return {**dict(row), "tools": json.loads(row["tools_json"])}


# ---- agents ----------------------------------------------------------------

def create_agent(name: str, description: str, mode: str,
                 allowed_servers: list[str], brain: str = "deterministic") -> dict:
    agent = {
        "id": new_id(),
        "name": name,
        "description": description,
        "mode": mode,
        "allowed_servers": allowed_servers,
        "brain": brain,
        "created_at": now(),
    }
    with connect() as conn:
        conn.execute(
            "INSERT INTO agents (id, name, description, mode, allowed_servers, brain, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (agent["id"], name, description, mode, json.dumps(allowed_servers), brain,
             agent["created_at"]),
        )
    return agent


def list_agents() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM agents ORDER BY created_at DESC").fetchall()
    return [{**dict(r), "allowed_servers": json.loads(r["allowed_servers"])} for r in rows]


def get_agent(agent_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
    if row is None:
        return None
    return {**dict(row), "allowed_servers": json.loads(row["allowed_servers"])}


# ---- executions & steps ----------------------------------------------------

def create_execution(agent_id: str, task: str, plan: list,
                     replay_of: str | None = None) -> dict:
    ex = {"id": new_id(), "agent_id": agent_id, "task": task, "status": "running",
          "started_at": now(), "plan": plan, "replay_of": replay_of}
    with connect() as conn:
        conn.execute(
            "INSERT INTO executions (id, agent_id, task, status, started_at, plan_json, replay_of) "
            "VALUES (?, ?, ?, 'running', ?, ?, ?)",
            (ex["id"], agent_id, task, ex["started_at"], json.dumps(plan), replay_of),
        )
    return ex


_COLUMN_MAP = {"plan": "plan_json", "result": "result_json"}


def update_execution(exec_id: str, **fields) -> None:
    sets, vals = [], []
    for key, value in fields.items():
        column = _COLUMN_MAP.get(key, key)
        sets.append(f"{column} = ?")
        vals.append(json.dumps(value) if isinstance(value, list) else value)
    vals.append(exec_id)
    with connect() as conn:
        conn.execute(f"UPDATE executions SET {', '.join(sets)} WHERE id = ?", vals)


def get_execution(exec_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM executions WHERE id = ?", (exec_id,)).fetchone()
    if row is None:
        return None
    return {**dict(row), "plan": json.loads(row["plan_json"])}


def list_executions() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, agent_id, task, status, started_at, finished_at, replay_of "
            "FROM executions ORDER BY started_at DESC LIMIT 50"
        ).fetchall()
    return [dict(r) for r in rows]


def add_step(exec_id: str, seq: int, server: str, tool: str, args: dict,
             reasoning: str, permission: str, status: str = "pending") -> str:
    step_id = new_id()
    with connect() as conn:
        conn.execute(
            "INSERT INTO steps (id, execution_id, seq, server, tool, args_json, "
            "reasoning, permission, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (step_id, exec_id, seq, server, tool, json.dumps(args), reasoning, permission, status),
        )
    return step_id


def update_step(step_id: str, **fields) -> None:
    sets, vals = [], []
    for key, value in fields.items():
        # *_json columns are always stored as JSON, even when the value is
        # a plain string (tool outputs are text).
        if key.endswith("_json") or isinstance(value, (dict, list)):
            vals.append(json.dumps(value))
        else:
            vals.append(value)
        sets.append(f"{key} = ?")
    vals.append(step_id)
    with connect() as conn:
        conn.execute(f"UPDATE steps SET {', '.join(sets)} WHERE id = ?", vals)


def list_steps(exec_id: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM steps WHERE execution_id = ? ORDER BY seq", (exec_id,)
        ).fetchall()
    steps = []
    for r in rows:
        d = dict(r)
        d["args"] = json.loads(d.pop("args_json"))
        try:
            d["result"] = json.loads(d["result_json"]) if d["result_json"] else None
        except json.JSONDecodeError:
            d["result"] = d["result_json"]   # legacy/plain-text results
        steps.append(d)
    return steps
