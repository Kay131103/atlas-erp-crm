# Atlas — Documentation Index

| Doc | What's in it | Read when… |
|---|---|---|
| [Setup & Running](setup.md) | Install, run demos/tests, MCP client config, troubleshooting | First time, or wiring into Claude Desktop / Cursor |
| [Architecture](architecture.md) | Layer diagram, module map, data flow, why the gateway exists | You need to *explain* the design in an interview |
| [MCP Tool Reference](mcp-tools.md) | All 7 tools: args, returns, errors, policy behavior | Writing an agent against the server, or adding a tool |
| [Guardrails Guide](guardrails.md) | The 3-stage pipeline, policy model, how to extend it | Discussing safety design or adding a control |
| [Evals Guide](evals.md) | Harness design, scenario anatomy, check builders, adding scenarios | Adding eval cases or swapping in a real LLM |
| [Data Dictionary](data-dictionary.md) | Every seed record, field meanings, reset semantics | Writing scenarios or tests against golden data |
| [Roadmap](roadmap.md) | Path to real Salesforce/SAP, LLM-in-the-loop, CI, multi-tenancy | Planning the next milestone |

## The one-paragraph version

Atlas is a self-contained project that demonstrates three enterprise-AI
concerns working together: an **MCP server** that exposes a *federated*
mock Salesforce (CRM) + SAP (ERP) estate as tools, a **guardrails
pipeline** (input screening → policy enforcement → PII redaction) that
every tool call passes through, and an **outcome-based eval harness**
that grades routing, answer correctness, and guardrail behavior. The
data is mock; the architecture is the transferable part.

## Source layout

```
proj2/
├── README.md            ← start here
├── demo.py              ← runs the eval suite
├── guardrails.py        ← the 3-stage guardrails pipeline
├── mock_erp/            ← mock Salesforce + SAP + federation gateway
├── mcp_server/          ← MCP server (7 tools) + server-free tool impls
├── evals/               ← harness + scenarios
├── tests/               ← 15 pytest unit tests
└── docs/                ← you are here
```
