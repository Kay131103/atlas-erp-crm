"""Browser UI for the hosted MCP server — an in-page MCP playground.

Served at "/" by server_http.py. Talks to the same-origin /mcp endpoint
with fetch: initialize -> tools/list -> tools/call, carrying the
mcp-session-id between calls. No build step, no dependencies.
"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Atlas ERP-CRM — MCP Playground</title>
<style>
  :root { --bg:#0d1117; --panel:#161b22; --border:#30363d; --text:#e6edf3;
          --dim:#8b949e; --accent:#58a6ff; --ok:#3fb950; --bad:#f85149; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font:14px/1.5 "Segoe UI",system-ui,sans-serif; }
  header { padding:18px 24px; border-bottom:1px solid var(--border);
           display:flex; align-items:baseline; gap:14px; }
  header h1 { font-size:18px; margin:0; }
  header .sub { color:var(--dim); font-size:12px; }
  header .dot { display:inline-block; width:8px; height:8px; border-radius:50%;
                background:var(--bad); margin-right:6px; }
  header .dot.up { background:var(--ok); }
  main { display:grid; grid-template-columns:300px 1fr; gap:16px;
         padding:16px 24px; max-width:1200px; margin:0 auto; }
  .panel { background:var(--panel); border:1px solid var(--border);
           border-radius:8px; padding:14px; }
  .panel h2 { font-size:12px; text-transform:uppercase; letter-spacing:.08em;
              color:var(--dim); margin:0 0 10px; }
  .tool { display:block; width:100%; text-align:left; margin:4px 0;
          padding:8px 10px; background:transparent; color:var(--text);
          border:1px solid var(--border); border-radius:6px; cursor:pointer;
          font-family:ui-monospace,Consolas,monospace; font-size:13px; }
  .tool:hover { border-color:var(--accent); }
  .tool.active { background:#1f6feb33; border-color:var(--accent); }
  .demo { margin-top:12px; }
  .demo .tool { color:var(--accent); font-size:12px; }
  label { display:block; color:var(--dim); font-size:12px; margin:10px 0 4px; }
  input, textarea { width:100%; background:var(--bg); color:var(--text);
          border:1px solid var(--border); border-radius:6px; padding:8px;
          font-family:ui-monospace,Consolas,monospace; font-size:13px; }
  input:focus, textarea:focus { outline:none; border-color:var(--accent); }
  .req { color:var(--bad); }
  .run { margin-top:14px; width:100%; padding:10px; background:#238636;
         border:none; color:#fff; border-radius:6px; font-size:14px;
         cursor:pointer; font-weight:600; }
  .run:disabled { background:#21262d; color:var(--dim); cursor:default; }
  #out { font-family:ui-monospace,Consolas,monospace; font-size:12.5px;
         white-space:pre-wrap; word-break:break-word; min-height:300px; }
  .meta { color:var(--dim); margin-bottom:10px; }
  .blocked { color:var(--bad); }
  .ok-tag { color:var(--ok); }
  .pill { display:inline-block; padding:2px 8px; border:1px solid var(--border);
          border-radius:999px; color:var(--dim); font-size:11px; margin-left:6px; }
</style>
</head>
<body>
<header>
  <h1>Atlas ERP-CRM</h1>
  <span class="sub">hosted MCP server · federated mock Salesforce + SAP</span>
  <span class="pill" id="status"><span class="dot" id="dot"></span>connecting</span>
</header>
<main>
  <div class="panel">
    <h2>Tools</h2>
    <div id="tools">loading…</div>
    <h2 style="margin-top:16px">Demo presets</h2>
    <div class="demo" id="presets">
      <button class="tool" data-preset="risk">At-risk accounts (credit)</button>
      <button class="tool" data-preset="overview">Northwind overview (federated)</button>
      <button class="tool" data-preset="delivery">Where is SAP-SO-1003?</button>
      <button class="tool" data-preset="blocked">Write attempt (expect refusal)</button>
    </div>
  </div>
  <div class="panel">
    <h2 id="current">Select a tool</h2>
    <div id="form"></div>
    <button class="run" id="run" disabled>Run tool</button>
    <h2 style="margin-top:18px">Output</h2>
    <div id="out" class="meta">Run a tool to see its JSON response here.</div>
  </div>
</main>
<script>
const PRESETS = {
  risk:    { tool: "list_at_risk_accounts", args: {} },
  overview:{ tool: "get_account_overview",  args: { account_id: "SF-ACC-001" } },
  delivery:{ tool: "get_delivery_status",   args: { order_id: "SAP-SO-1003" } },
  blocked: { tool: "create_case", args: { account_id: "SF-ACC-003",
             subject: "Escalate delivery complaint", priority: "high" } },
};
let sessionId = null, reqId = 0, TOOLS = {}, active = null;

function out(text, cls) {
  const el = document.getElementById("out");
  el.className = cls || "";
  el.textContent = text;
}
function setStatus(up) {
  document.getElementById("dot").className = "dot" + (up ? " up" : "");
  document.getElementById("dot").nextSibling.textContent = up ? "connected" : "connecting";
}

async function mcp(method, params) {
  const headers = { "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream" };
  if (sessionId) headers["mcp-session-id"] = sessionId;
  const res = await fetch("/mcp", { method: "POST", headers,
    body: JSON.stringify({ jsonrpc: "2.0", id: ++reqId, method, params }) });
  const sid = res.headers.get("mcp-session-id");
  if (sid && !sessionId) { sessionId = sid; setStatus(true); }
  const text = await res.text();
  const line = text.split("\\n").find(l => l.startsWith("data: "));
  if (!line) throw new Error("no data line: " + (text || res.statusText));
  const msg = JSON.parse(line.slice(6));
  if (msg.error) throw new Error(JSON.stringify(msg.error));
  return msg.result;
}

function selectTool(name) {
  active = name;
  document.querySelectorAll("#tools .tool").forEach(b =>
    b.classList.toggle("active", b.dataset.tool === name));
  const t = TOOLS[name];
  document.getElementById("current").textContent = name;
  const form = document.getElementById("form");
  form.innerHTML = "";
  const props = (t.inputSchema && t.inputSchema.properties) || {};
  const req = new Set((t.inputSchema && t.inputSchema.required) || []);
  for (const [key, schema] of Object.entries(props)) {
    const label = document.createElement("label");
    label.innerHTML = key + (req.has(key) ? ' <span class="req">*</span>' : "") +
      (schema.description ? " — " + schema.description : "");
    form.appendChild(label);
    const input = document.createElement("input");
    input.id = "arg_" + key;
    if (PRESETS.blocked.args[key] && name === "create_case") {} // leave blank
    form.appendChild(input);
  }
  document.getElementById("run").disabled = Object.keys(props).length
    ? false : false;
  out("Ready. Click Run to call " + name + " on the hosted server.", "meta");
}

function collectArgs() {
  const t = TOOLS[active];
  const props = (t.inputSchema && t.inputSchema.properties) || {};
  const args = {};
  for (const key of Object.keys(props)) {
    const el = document.getElementById("arg_" + key);
    if (el && el.value.trim() !== "") args[key] = el.value.trim();
  }
  return args;
}

async function run() {
  const btn = document.getElementById("run");
  btn.disabled = true; btn.textContent = "Calling…";
  const args = collectArgs();
  const started = performance.now();
  out("POST /mcp → tools/call " + active + "\\n" + JSON.stringify(args, null, 2), "meta");
  try {
    const result = await mcp("tools/call", { name: active, arguments: args });
    const ms = Math.round(performance.now() - started);
    const text = (result.content && result.content[0] && result.content[0].text) || "";
    let pretty = text;
    try { pretty = JSON.stringify(JSON.parse(text), null, 2); } catch (_) {}
    const blocked = /"error":\\s*"guardrail"/.test(text);
    out("← " + ms + "ms\\n" + pretty,
        blocked ? "blocked" : "ok-tag");
  } catch (e) {
    out("Error: " + e.message, "blocked");
  }
  btn.disabled = false; btn.textContent = "Run tool";
}

async function boot() {
  try {
    const first = performance.now();
    await mcp("initialize", {
      protocolVersion: "2025-03-26", capabilities: {},
      clientInfo: { name: "atlas-playground", version: "1.0" },
    });
    const listing = await mcp("tools/list", {});
    TOOLS = {};
    for (const t of listing.tools) TOOLS[t.name] = t;
    const box = document.getElementById("tools");
    box.innerHTML = "";
    for (const name of Object.keys(TOOLS)) {
      const b = document.createElement("button");
      b.className = "tool"; b.dataset.tool = name; b.textContent = name;
      b.onclick = () => selectTool(name);
      box.appendChild(b);
    }
    const ms = Math.round(performance.now() - first);
    out("Connected in " + ms + "ms · " + Object.keys(TOOLS).length +
        " tools available. Pick a tool or a demo preset.", "meta");
    selectTool("list_at_risk_accounts");
  } catch (e) {
    out("Connection failed: " + e.message +
        "\\n(Free tier may be cold-starting — wait ~30s and reload.)", "blocked");
  }
}

document.getElementById("run").onclick = run;
document.querySelectorAll("#presets .tool").forEach(b => {
  b.onclick = () => {
    const p = PRESETS[b.dataset.preset];
    selectTool(p.tool);
    for (const [k, v] of Object.entries(p.args)) {
      const el = document.getElementById("arg_" + k);
      if (el) el.value = v;
    }
    run();
  };
});
boot();
</script>
</body>
</html>
"""
