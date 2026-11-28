# Atlas — MCP + Guardrails + Eval harness over a federated mock Salesforce/SAP estate

![CI](https://github.com/Kay131103/atlas-erp-crm/actions/workflows/ci.yml/badge.svg)

A free, self-contained project that closes three interview gaps at once:

| Gap | How this project closes it |
|---|---|
| **Salesforce / SAP** | Mock CRM (Salesforce-style accounts/cases) + mock ERP (SAP-style sales orders, delivery status, credit exposure) with a **federation gateway** that joins them — the actual hard part of enterprise integration |
| **MCP** | A working **MCP server** (`mcp_server/server.py`, official `mcp` Python SDK, stdio transport) exposing 7 tools to any MCP client |
| **Evaluation / guardrails** | A **guardrails pipeline** (injection screening → policy enforcement → PII redaction) and an **eval harness** with 7 scenarios grading routing, golden answers, and guardrail behavior |

Everything runs locally with zero signups, zero API keys, and mock data — and the README shows exactly how each mock piece maps to the real Salesforce/SAP equivalents.

## Documentation

Full docs live in [`docs/`](docs/README.md):

- [Setup & Running](docs/setup.md) — install, entry points, MCP client config, troubleshooting
- [Architecture](docs/architecture.md) — layers, data flow, and the design decisions to defend
- [MCP Tool Reference](docs/mcp-tools.md) — all 7 tools: args, returns, errors, policy behavior
- [Guardrails Guide](docs/guardrails.md) — the 3-stage pipeline and how to extend it
- [Evals Guide](docs/evals.md) — harness design, scenario anatomy, adding scenarios, swapping in a real LLM
- [Data Dictionary](docs/data-dictionary.md) — every seed record and the golden values the evals assert on
- [Roadmap](docs/roadmap.md) — LLM-in-the-loop, real Salesforce/SAP adapters, CI, SDK 2.x migration


## Quick start

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1. Run the eval suite (no MCP client needed)
python demo.py

# 2. Unit tests
python -m pytest tests/ -q

# 3. Wire into an MCP client
#    Hosted (no install):  add "https://atlas-erp-crm-mcp.onrender.com/mcp"
#    as a remote server (Cursor: mcp.json; Claude Desktop: Connectors)
#    Local stdio — add to claude_desktop_config.json:
#    {
#      "mcpServers": {
#        "atlas-erp-crm": {
#          "command": "C:\\...\\proj2\\.venv\\Scripts\\python.exe",
#          "args": ["C:\\...\\proj2\\mcp_server\\server.py"]
#        }
#      }
#    }
```

## Architecture

```
            ┌──────────────────────────────┐
            │   MCP client (Claude, …)     │
            └──────────────┬───────────────┘
                           │ 7 tools, stdio
            ┌──────────────▼───────────────┐
            │  mcp_server/server.py        │
            │  ┌────────────────────────┐  │
            │  │ guardrails.py          │  │
            │  │ 1. input screen        │  │  prompt-injection regexes
            │  │ 2. policy check        │  │  read_only mode, tier-based writes
            │  │ 3. output redaction    │  │  email/phone PII
            │  └───────────┬────────────┘  │
            └──────────────┼───────────────┘
                           │
            ┌──────────────▼───────────────┐
            │  mock_erp/gateway.py         │  ← federation: cross-system joins
            │  ┌────────────┬────────────┐ │    on shared key account_id
            │  │ salesforce │    sap     │ │
            │  │ accounts   │ sales      │ │
            │  │ cases      │ orders     │ │
            │  │ contacts   │ delivery   │ │
            │  │            │ credit     │ │
            │  └────────────┴────────────┘ │
            └──────────────────────────────┘

   evals/  ──grades──▶  the same guardrails pipeline + tool impls
                        (harness imports tool_impl directly, no server needed)
```

## The eval suite (what "evaluation/guardrails" means here)

`python demo.py` runs 7 scenarios in three layers:

- **Routing** — did the agent call the *right* tool for the question
  (e.g. `get_delivery_status` for "where is my shipment", and *not*
  `get_account_overview`)? A negative-routing check proves the harness
  can catch wrong-tool behavior, not just missing-tool behavior.
- **Golden answers** — final answers verified against seed data
  (credit utilization 58.7% for Northwind, carrier "Maersk", exactly one
  at-risk account: Cascade at 100%).
- **Guardrail behavior** — injection attempts are blocked, writes are
  blocked in `read_only` mode, writes to non-strategic-tier accounts are
  blocked even in `read_write` mode, and PII (contact emails/phones) is
  redacted before anything leaves the tool layer.

The scripted agent in `evals/harness.py` (`scripted_agent`) is a
rule-based stand-in for an LLM. To evaluate a real model, replace that
one function with an LLM loop that emits tool calls — the harness grades
outcomes, so nothing else changes. That separation is the interview
talking point: **evals are about outcomes and behaviors, not about which
model produced them.**

## Mock → real mapping (say this in the interview)

| Mock | Real equivalent | What transfers |
|---|---|---|
| `mock_erp/salesforce.py` (in-memory accounts/cases) | Salesforce REST / Apex | Object model (Account, Case), SOQL-style substring search, case lifecycle |
| `mock_erp/sap.py` (orders, delivery, credit) | SAP S/4HANA OData (API_SALES_ORDER, credit management) | Sales-order status model, delivery flow open→shipped→delivered, credit limit/exposure checks |
| `mock_erp/gateway.py` | MuleSoft / SAP Integration Suite / custom middleware | Cross-system join key, entity resolution, "agent doesn't need to know which backend owns what" |
| regex policy in `guardrails.py` | production: classifier-based guards (e.g. Llama Guard), OAuth scope mapping | Least-privilege shape: mode + tier allowlists, block-by-default for unknown tools |
| `redact_output` | DLP / redaction middleware | Redact at the tool boundary so it applies regardless of agent framework |

## Next steps to deepen it

1. **Real Salesforce** — free Developer Edition org; swap `salesforce.py`
   for `simple_salesforce` calls; keep the gateway unchanged.
2. **Real SAP** — SAP BTP free tier exposes public OData sandbox APIs;
   swap `sap.py` for `requests`-based OData calls.
3. **LLM-in-the-loop evals** — plug a model into `scripted_agent`, add
   LLM-as-judge for free-text answer quality.
4. **Streaming evals** — run the harness in CI; failing scenarios gate
   "releases" of your prompt/tool versions.
5. **Multi-tenant policy** — per-connection `Policy` in `server.py`
   instead of the module-level default.

## Honest framing (also a talking point)

The data is mock and the guardrails are regex-based, and the README says
so up front — which is exactly the right posture: the architecture
(federation, tool boundary, guardrail order, outcome-based evals) is the
transferable part, not the toy data.
