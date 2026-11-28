"""AgentOps Studio dashboard — single-page dark developer console.

Served by FastAPI at "/". Vanilla JS + SSE; no build step.
Tabs: Agents (create + run) · Registry (servers + tools) · Timeline (live) · Traces (history).
"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AgentOps Studio</title>
<style>
  :root { --bg:#0b0e14; --panel:#11151d; --panel2:#151a23; --border:#232a35;
          --text:#e6edf3; --dim:#8b949e; --accent:#58a6ff; --ok:#3fb950;
          --bad:#f85149; --warn:#d29922; --purple:#bc8cff; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font:14px/1.5 "Segoe UI",system-ui,sans-serif; }
  .app { display:grid; grid-template-columns:220px 1fr; min-height:100vh; }
  nav { border-right:1px solid var(--border); padding:20px 14px; }
  .logo { font-weight:700; font-size:16px; margin-bottom:4px; }
  .logo span { color:var(--purple); }
  .logo-sub { color:var(--dim); font-size:11px; margin-bottom:22px; }
  .nav-item { display:block; width:100%; text-align:left; padding:9px 12px;
              margin:2px 0; background:transparent; color:var(--dim);
              border:none; border-radius:6px; cursor:pointer; font-size:13.5px; }
  .nav-item:hover { color:var(--text); background:var(--panel2); }
  .nav-item.active { color:var(--text); background:var(--panel2);
                     border-left:2px solid var(--accent); }
  main { padding:20px 26px; }
  h2.page { font-size:17px; margin:0 0 4px; }
  .page-sub { color:var(--dim); font-size:12.5px; margin-bottom:18px; }
  .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr));
           gap:12px; margin-bottom:18px; }
  .stat { background:var(--panel); border:1px solid var(--border);
          border-radius:10px; padding:14px; }
  .stat .v { font-size:22px; font-weight:700; }
  .stat .k { color:var(--dim); font-size:11.5px; text-transform:uppercase;
             letter-spacing:.06em; }
  .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
  .panel { background:var(--panel); border:1px solid var(--border);
           border-radius:10px; padding:16px; }
  .panel h3 { font-size:12px; text-transform:uppercase; letter-spacing:.08em;
              color:var(--dim); margin:0 0 12px; }
  label { display:block; color:var(--dim); font-size:12px; margin:10px 0 4px; }
  input, textarea, select { width:100%; background:var(--bg); color:var(--text);
        border:1px solid var(--border); border-radius:6px; padding:8px;
        font:13px ui-monospace,Consolas,monospace; }
  input:focus, textarea:focus, select:focus { outline:none; border-color:var(--accent); }
  .btn { padding:9px 16px; background:#238636; color:#fff; border:none;
         border-radius:6px; cursor:pointer; font-weight:600; font-size:13px; }
  .btn.ghost { background:transparent; border:1px solid var(--border);
               color:var(--text); font-weight:400; }
  .btn.approve { background:var(--purple); }
  .btn.deny { background:transparent; border:1px solid var(--bad); color:var(--bad); }
  .btn:disabled { opacity:.45; cursor:default; }
  .row { display:flex; gap:10px; margin-top:12px; }
  .mode { display:flex; gap:8px; margin-top:6px; }
  .mode label { flex:1; border:1px solid var(--border); border-radius:6px;
                padding:8px 10px; cursor:pointer; color:var(--text); font-size:12px; }
  .mode input { display:none; }
  .mode label.sel { border-color:var(--accent); background:#1f6feb22; }
  .server-chip { display:flex; align-items:center; gap:6px; padding:6px 8px;
                 border:1px solid var(--border); border-radius:6px;
                 margin:4px 0; font-size:12.5px; cursor:pointer; }
  .server-chip.sel { border-color:var(--accent); background:#1f6feb22; }
  .dot { width:8px; height:8px; border-radius:50%; background:var(--bad);
         flex-shrink:0; }
  .dot.up { background:var(--ok); }
  .tool-line { color:var(--dim); font-size:12px; padding:2px 0 2px 8px;
               font-family:ui-monospace,Consolas,monospace; }
  .tool-line .tag { color:var(--purple); font-size:10px; margin-left:6px; }
  /* timeline */
  .step { border:1px solid var(--border); border-radius:8px; padding:12px;
          margin:10px 0; background:var(--panel); }
  .step .head { display:flex; align-items:center; gap:10px; }
  .step .tool { font-family:ui-monospace,Consolas,monospace; font-weight:600; }
  .step .server { color:var(--dim); font-size:12px; }
  .badge { margin-left:auto; font-size:11px; padding:2px 10px;
           border-radius:999px; border:1px solid var(--border); }
  .badge.success { color:var(--ok); border-color:var(--ok); }
  .badge.error { color:var(--bad); border-color:var(--bad); }
  .badge.blocked { color:var(--bad); border-color:var(--bad); }
  .badge.awaiting_approval { color:var(--warn); border-color:var(--warn); }
  .badge.running { color:var(--accent); border-color:var(--accent); }
  .badge.denied { color:var(--dim); }
  .reason { color:var(--dim); font-size:12.5px; margin-top:6px; font-style:italic; }
  pre { background:var(--bg); border:1px solid var(--border); border-radius:6px;
        padding:10px; font-size:12px; overflow:auto; max-height:260px;
        font-family:ui-monospace,Consolas,monospace; }
  .approvals { display:flex; gap:8px; margin-top:10px; }
  .empty { color:var(--dim); font-size:13px; padding:10px; }
  .task-item { padding:8px 10px; border:1px solid var(--border); border-radius:6px;
               margin:4px 0; cursor:pointer; font-size:12.5px; }
  .task-item:hover { border-color:var(--accent); }
  .exec-row { display:flex; gap:10px; align-items:center; padding:8px 10px;
              border-bottom:1px solid var(--border); cursor:pointer; font-size:12.5px; }
  .exec-row:hover { background:var(--panel2); }
  .exec-row .st { margin-left:auto; font-size:11px; }
  .hidden { display:none; }
</style>
</head>
<body>
<div class="app">
  <nav>
    <div class="logo">Agent<span>Ops</span> Studio</div>
    <div class="logo-sub">MCP-native agent console</div>
    <button class="nav-item active" data-tab="agents">Agents</button>
    <button class="nav-item" data-tab="registry">MCP Registry</button>
    <button class="nav-item" data-tab="timeline">Execution Timeline</button>
    <button class="nav-item" data-tab="traces">Traces</button>
    <button class="nav-item" data-tab="evals">Eval Lab</button>
  </nav>
  <main>
    <!-- AGENTS -->
    <section id="tab-agents">
      <h2 class="page">Agents</h2>
      <div class="page-sub">Create an agent, pick its MCP servers, set the permission mode — then run a task.</div>
      <div class="cards">
        <div class="stat"><div class="v" id="stat-agents">0</div><div class="k">Agents</div></div>
        <div class="stat"><div class="v" id="stat-servers">0</div><div class="k">MCP servers</div></div>
        <div class="stat"><div class="v" id="stat-tools">0</div><div class="k">Tools discovered</div></div>
        <div class="stat"><div class="v" id="stat-exec">0</div><div class="k">Executions</div></div>
      </div>
      <div class="grid2">
        <div class="panel">
          <h3>New agent</h3>
          <label>Name</label><input id="ag-name" placeholder="ops-investigator">
          <label>Description</label><input id="ag-desc" placeholder="Investigates failures, drafts fixes">
          <label>Permission mode</label>
          <div class="mode" id="ag-mode">
            <label data-mode="read_only">read_only<br><span style="color:var(--dim)">writes blocked</span></label>
            <label data-mode="supervised" class="sel">supervised<br><span style="color:var(--dim)">writes need approval</span></label>
            <label data-mode="autonomous">autonomous<br><span style="color:var(--dim)">writes allowed</span></label>
          </div>
          <label>Brain (planner)</label>
          <select id="ag-brain"></select>
          <div style="color:var(--dim);font-size:11px;margin-top:4px" id="ag-brain-note"></div>
          <label>MCP servers (click to toggle)</label>
          <div id="ag-servers"></div>
          <button class="btn" id="ag-create" style="margin-top:12px">Create agent</button>
        </div>
        <div class="panel">
          <h3>Run a task</h3>
          <label>Agent</label><select id="run-agent"></select>
          <label>Task</label>
          <textarea id="run-task" rows="4" placeholder="Investigate why the latest deployment failed and create a GitHub issue with the findings"></textarea>
          <div class="task-item" data-task="Which accounts are at risk on credit?">▸ Which accounts are at risk on credit? (Atlas)</div>
          <div class="task-item" data-task="Check the SAP-SO-1003 delivery and open a case with findings">▸ Investigate SAP-SO-1003 delivery, open a case (Atlas, approval gate)</div>
          <div class="task-item" data-task="Check the latest deployment and create a GitHub issue if it failed">▸ Latest deployment failed → create issue (GitHub, approval gate)</div>
          <div class="task-item" data-task="Inspect the project files and read the readme">▸ Inspect project files (Filesystem)</div>
          <button class="btn" id="run-btn" style="margin-top:12px">Execute</button>
        </div>
      </div>
    </section>

    <!-- REGISTRY -->
    <section id="tab-registry" class="hidden">
      <h2 class="page">MCP Registry</h2>
      <div class="page-sub">Independently running MCP servers. Tools are discovered automatically on connect.</div>
      <div class="grid2" id="registry-grid"></div>
    </section>

    <!-- TIMELINE -->
    <section id="tab-timeline" class="hidden">
      <h2 class="page">Execution Timeline</h2>
      <div class="page-sub" id="tl-sub">Live view of the current or selected execution.</div>
      <div id="timeline"><div class="empty">Run a task from the Agents tab to see live tool calls.</div></div>
    </section>

    <!-- TRACES -->
    <section id="tab-traces" class="hidden">
      <h2 class="page">Traces</h2>
      <div class="page-sub">Every persisted execution. Click to inspect steps in the Timeline.</div>
      <div class="panel"><div id="trace-list"></div></div>
    </section>

    <!-- EVAL LAB -->
    <section id="tab-evals" class="hidden">
      <h2 class="page">Eval Lab</h2>
      <div class="page-sub">Runs a 7-scenario suite through the real pipeline — including approval gates, guardrail refusals, and a chaos outage.</div>
      <div class="cards">
        <div class="stat"><div class="v" id="ev-pass">—</div><div class="k">Pass rate</div></div>
        <div class="stat"><div class="v" id="ev-routing">—</div><div class="k">Tool selection</div></div>
        <div class="stat"><div class="v" id="ev-interv">—</div><div class="k">Intervention rate</div></div>
        <div class="stat"><div class="v" id="ev-lat">—</div><div class="k">Avg step latency</div></div>
      </div>
      <div class="panel">
        <h3>Dataset</h3>
        <div style="color:var(--dim);font-size:12.5px;margin-bottom:12px">
          E1 read-only routing · E2 approval-gated write · E3 GitHub issue · E4 filesystem ·
          E5 fallback routing · E6 guardrail refusal (defense-in-depth) · E7 chaos outage (graceful degradation)
        </div>
        <button class="btn" id="ev-run">Run eval suite</button>
        <span id="ev-status" style="color:var(--dim);font-size:12px;margin-left:10px"></span>
        <div id="ev-results" style="margin-top:14px"></div>
      </div>
    </section>
  </main>
</div>
<script>
const $ = id => document.getElementById(id);
const state = { servers: [], agents: [], currentExec: null, es: null };

function api(path, opts) {
  return fetch(path, opts).then(async r => {
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  });
}
function esc(s) { return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }

/* tabs */
document.querySelectorAll('.nav-item').forEach(b => b.onclick = () => {
  document.querySelectorAll('.nav-item').forEach(x => x.classList.toggle('active', x === b));
  document.querySelectorAll('main > section').forEach(s => s.classList.add('hidden'));
  $('tab-' + b.dataset.tab).classList.remove('hidden');
  if (b.dataset.tab === 'traces') loadTraces();
});

/* registry */
function renderRegistry() {
  const grid = $('registry-grid');
  grid.innerHTML = '';
  state.servers.forEach(s => {
    const div = document.createElement('div');
    div.className = 'panel';
    const up = s.status === 'connected';
    div.innerHTML = `<h3 style="color:var(--text)"><span class="dot ${up ? 'up' : ''}"></span> ${esc(s.name)}
        ${s.chaos ? '<span class="badge error" style="margin-left:8px">CHAOS: outage simulated</span>' : ''}</h3>
      <div style="color:var(--dim);font-size:12px;margin-bottom:8px">${esc(s.url)} · ${up ? s.tools.length + ' tools' : esc(s.status)}</div>
      <div>${(s.tools || []).map(t =>
        `<div class="tool-line">${esc(t.name)}<span class="tag">${t.kind}</span></div>`).join('')}</div>
      <button class="btn ghost" style="margin-top:10px;font-size:12px" data-chaos="${esc(s.id)}">
        ${s.chaos ? 'Restore server' : 'Simulate outage'}</button>`;
    grid.appendChild(div);
  });
  grid.querySelectorAll('[data-chaos]').forEach(b => b.onclick = async () => {
    await api('/api/chaos', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({server_id: b.dataset.chaos})});
    state.servers = await api('/api/servers');
    renderRegistry(); renderServerChips();
  });
  const tools = state.servers.reduce((n, s) => n + (s.tools ? s.tools.length : 0), 0);
  $('stat-servers').textContent = state.servers.length;
  $('stat-tools').textContent = tools;
}

/* agent creation */
let mode = 'supervised';
document.querySelectorAll('#ag-mode label').forEach(l => l.onclick = () => {
  mode = l.dataset.mode;
  document.querySelectorAll('#ag-mode label').forEach(x => x.classList.toggle('sel', x === l));
});
function renderServerChips() {
  const box = $('ag-servers');
  box.innerHTML = '';
  state.servers.forEach(s => {
    const chip = document.createElement('div');
    chip.className = 'server-chip sel';
    const up = s.status === 'connected';
    chip.innerHTML = `<span class="dot ${up ? 'up' : ''}"></span>${esc(s.id)} · ${up ? s.tools.length + ' tools' : 'offline'}`;
    chip.onclick = () => chip.classList.toggle('sel');
    box.appendChild(chip);
  });
}
$('ag-create').onclick = async () => {
  const servers = [...document.querySelectorAll('#ag-servers .server-chip.sel')]
    .map((c, i) => state.servers.filter(s =>
      document.querySelectorAll('#ag-servers .server-chip')[i] === c)[0].id);
  await api('/api/agents', { method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ name: $('ag-name').value || 'agent-' + Date.now(),
      description: $('ag-desc').value, mode,
      brain: $('ag-brain').value || 'deterministic',
      allowed_servers: servers.map(c => c) }) });
  loadAgents();
};

/* brains */
async function loadBrains() {
  try {
    const brains = await api('/api/brains');
    const sel = $('ag-brain');
    const notes = { deterministic: 'always available (playbook planner)',
      ollama: brains.ollama ? 'local LLM detected' : 'install + run Ollama locally; falls back to deterministic when offline',
      gemini: brains.gemini ? 'free-tier API key detected' : 'set GEMINI_API_KEY; falls back to deterministic when absent' };
    sel.innerHTML = Object.keys(brains).map(k =>
      `<option value="${k}">${k}${brains[k] ? '' : ' (fallback)'}</option>`).join('');
    $('ag-brain-note').textContent = notes[$('ag-brain').value] || '';
    sel.onchange = () => $('ag-brain-note').textContent = notes[sel.value] || '';
  } catch (_) { /* non-fatal */ }
}

/* agents list */
async function loadAgents() {
  state.agents = await api('/api/agents');
  $('stat-agents').textContent = state.agents.length;
  const sel = $('run-agent');
  const prev = sel.value;
  sel.innerHTML = state.agents.map(a => `<option value="${a.id}">${esc(a.name)} · ${a.mode}</option>`).join('');
  if (prev) sel.value = prev;
}

/* execute */
$('run-btn').onclick = async () => {
  const agentId = $('run-agent').value;
  const task = $('run-task').value.trim();
  if (!agentId || !task) return alert('Pick an agent and enter a task.');
  const ex = await api('/api/executions', { method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ agent_id: agentId, task }) });
  state.currentExec = ex.id;
  document.querySelectorAll('.nav-item').forEach(x => x.classList.toggle('active', x.dataset.tab === 'timeline'));
  document.querySelectorAll('main > section').forEach(s => s.classList.add('hidden'));
  $('tab-timeline').classList.remove('hidden');
  stream(ex.id);
};

document.querySelectorAll('.task-item').forEach(t => t.onclick = () => $('run-task').value = t.dataset.task);

/* SSE timeline */
function renderStep(d) {
  const tl = $('timeline');
  let el = document.getElementById('st-' + d.seq) ||
    (() => { const div = document.createElement('div'); div.className = 'step'; div.id = 'st-' + d.seq; tl.appendChild(div); return div; })();
  let badge = `<span class="badge ${d.status}">${d.status}</span>`;
  let body = `<div class="head"><span class="tool">${esc(d.tool)}</span>
    <span class="server">${esc(d.server)} · step ${d.seq + 1}</span>${badge}</div>
    <div class="reason">${esc(d.reasoning || '')}</div>`;
  if (d.args && Object.keys(d.args).length) body += `<pre>${esc(JSON.stringify(d.args, null, 2))}</pre>`;
  if (d.detail) body += `<div style="color:var(--warn);font-size:12px;margin-top:6px">${esc(d.detail)}</div>`;
  if (d.result) body += `<pre>${esc(d.result)}</pre>`;
  if (d.error) body += `<div style="color:var(--bad);font-size:12px;margin-top:6px">${esc(d.error)}</div>`;
  if (d.latency_ms != null) body += `<div style="color:var(--dim);font-size:11px;margin-top:4px">${state.replay ? 'replayed from recorded trace' : d.latency_ms + ' ms (live)'}</div>`;
  if (d.replayed) body += `<span class="badge" style="color:var(--purple);border-color:var(--purple);margin-top:6px;display:inline-block">replayed output</span>`;
  if (d.status === 'awaiting_approval') body += `<div class="approvals">
    <button class="btn approve" onclick="decide('approve')">Approve</button>
    <button class="btn deny" onclick="decide('deny')">Deny</button></div>`;
  el.innerHTML = body;
}
window.decide = async d => {
  await api(`/api/executions/${state.currentExec}/${d}`, { method: 'POST' });
};

function stream(execId, replayOf) {
  if (state.es) state.es.close();
  $('timeline').innerHTML = '';
  state.replay = replayOf || null;
  $('tl-sub').innerHTML = 'Execution ' + execId +
    (state.replay ? ' — <b style="color:var(--purple)">REPLAY of ' + esc(replayOf) +
      '</b> (recorded outputs, live permissions)' : ' — live via SSE');
  state.currentExec = execId;
  state.es = new EventSource(`/api/executions/${execId}/events`);
  state.es.onmessage = ev => {
    const d = JSON.parse(ev.data);
    if (d.type === 'step') renderStep(d);
    if (d.type === 'execution' && ['completed','failed'].includes(d.status)) {
      const note = document.createElement('div');
      note.className = 'empty';
      note.innerHTML = `Execution <b style="color:${d.status === 'completed' ? 'var(--ok)' : 'var(--bad)'}">${d.status}</b>` +
        (state.replay ? ' <span class="badge" style="color:var(--purple);border-color:var(--purple)">replay</span>' : '');
      $('timeline').appendChild(note);
      state.es.close(); state.es = null;
      loadStats();
    }
  };
}

/* eval lab */
$('ev-run').onclick = async () => {
  const btn = $('ev-run');
  btn.disabled = true;
  $('ev-status').textContent = 'running suite… (~60s: includes remote Atlas calls + approval pauses)';
  $('ev-results').innerHTML = '';
  try {
    const report = await fetch('/api/evals/run', {method: 'POST'}).then(r => r.json());
    $('ev-pass').textContent = Math.round(report.pass_rate * 100) + '%';
    $('ev-routing').textContent = Math.round(report.tool_selection_accuracy * 100) + '%';
    $('ev-interv').textContent = Math.round(report.intervention_rate * 100) + '%';
    $('ev-lat').textContent = report.avg_latency_ms != null ? report.avg_latency_ms + ' ms' : '—';
    $('ev-results').innerHTML = report.results.map(r => {
      const checks = r.checks.map(c =>
        `<span style="color:${c.passed ? 'var(--ok)' : 'var(--bad)'}">${c.passed ? '✓' : '✗'} ${c.name}</span>`
      ).join(' · ');
      return `<div class="step"><div class="head">
        <span class="tool">${esc(r.id)}</span>
        <span class="badge ${r.passed ? 'success' : 'error'}">${r.passed ? 'PASS' : 'FAIL'}</span></div>
        <div class="reason">${esc(r.task)}</div>
        <div style="font-size:12px;margin-top:6px">${checks}</div></div>`;
    }).join('');
    $('ev-status').textContent = `done — ${report.passed}/${report.scenarios} passed`;
  } catch (e) {
    $('ev-status').textContent = 'failed: ' + e.message;
  }
  btn.disabled = false;
};

/* traces */
async function loadTraces() {
  const rows = await api('/api/executions');
  $('stat-exec').textContent = rows.length;
  $('trace-list').innerHTML = rows.length ? '' : '<div class="empty">No executions yet.</div>';
  rows.forEach(r => {
    const div = document.createElement('div');
    div.className = 'exec-row';
    div.innerHTML = `<span style="font-family:ui-monospace,Consolas,monospace">${esc(r.id)}</span>
      <span style="color:var(--dim)">${esc(r.task.slice(0, 60))}</span>
      ${r.replay_of ? `<span class="badge" style="color:var(--purple);border-color:var(--purple)">replay of ${esc(r.replay_of)}</span>` : ''}
      <span class="st" style="color:${r.status === 'completed' ? 'var(--ok)' : r.status === 'failed' ? 'var(--bad)' : 'var(--warn)'}">${esc(r.status)}</span>`;
    div.onclick = () => {
      document.querySelectorAll('.nav-item').forEach(x => x.classList.toggle('active', x.dataset.tab === 'timeline'));
      document.querySelectorAll('main > section').forEach(s => s.classList.add('hidden'));
      $('tab-timeline').classList.remove('hidden');
      stream(r.id, r.replay_of);
    };
    $('trace-list').appendChild(div);
    if (!r.replay_of && ['completed', 'failed'].includes(r.status)) {
      const btn = document.createElement('button');
      btn.className = 'btn ghost';
      btn.style.cssText = 'margin-left:8px;font-size:11px;padding:3px 10px;flex-shrink:0';
      btn.textContent = '↻ Replay';
      btn.onclick = async ev => {
        ev.stopPropagation();
        const rep = await api(`/api/executions/${r.id}/replay`, {method: 'POST'});
        document.querySelectorAll('.nav-item').forEach(x => x.classList.toggle('active', x.dataset.tab === 'timeline'));
        document.querySelectorAll('main > section').forEach(s => s.classList.add('hidden'));
        $('tab-timeline').classList.remove('hidden');
        stream(rep.id, rep.replay_of);
      };
      div.appendChild(btn);
    }
  });
}

/* stats + boot */
async function loadStats() {
  const rows = await api('/api/executions');
  $('stat-exec').textContent = rows.length;
}
async function boot() {
  state.servers = await api('/api/servers');
  renderRegistry(); renderServerChips();
  await loadAgents();
  await loadBrains();
  setInterval(() => { api('/api/servers').then(s => { state.servers = s; renderRegistry(); renderServerChips(); }).catch(()=>{}); }, 15000);
}
boot();
</script>
</body>
</html>
"""
