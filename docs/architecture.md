# Architecture

## Layer diagram

```
            ┌──────────────────────────────┐
            │   MCP client (Claude, …)     │
            └──────────────┬───────────────┘
                           │ 7 tools, stdio transport
            ┌──────────────▼───────────────┐
            │  mcp_server/server.py        │
            │  ┌────────────────────────┐  │
            │  │ guardrails.py          │  │
            │  │ 1. input screen        │  │  prompt-injection regexes
            │  │ 2. policy check        │  │  read_only mode, tier writes
            │  │ 3. output redaction    │  │  email / phone PII
            │  └───────────┬────────────┘  │
            └──────────────┼───────────────┘
                           │
            ┌──────────────▼───────────────┐
            │  mock_erp/gateway.py         │  ← federation: cross-system
            │  ┌────────────┬────────────┐ │    joins on shared key
            │  │ salesforce │    sap     │ │    account_id
            │  │ accounts   │ sales      │ │
            │  │ cases      │ orders     │ │
            │  │ contacts   │ delivery   │ │
            │  │            │ credit     │ │
            │  └────────────┴────────────┘ │
            └──────────────────────────────┘

   evals/  ──grades──▶  the SAME guardrails pipeline + tool impls
                        (imports tool_impl directly, no server needed)
```

## The four modules and their contracts

| Module | Responsibility | Key contract |
|---|---|---|
| `mock_erp/` | The "backends". In-memory, deterministic, seed data. | Nothing here knows about MCP, guardrails, or evals. |
| `mock_erp/gateway.py` | Federation: resolves entities across systems, joins them on `account_id`. | Callers pass *one* identifier; the gateway figures out which systems to hit. |
| `guardrails.py` | Enforcement around every tool call. | Pure functions: `(args, policy) → Verdict`. No I/O, no backend knowledge. |
| `mcp_server/` | Protocol + plumbing. | `tool_impl.py` holds handlers with **no MCP imports**, so the eval harness can use them directly. |
| `evals/` | Outcome-based grading. | The harness never inspects the agent — only tool calls and outputs. |

## Design decisions worth defending

### 1. The federation gateway is the integration insight

An enterprise agent shouldn't need to know *which backend owns which
entity* — that knowledge belongs in the integration layer:

- `gateway.resolve_account()` resolves by exact ID (`SF-ACC-*`) or by
  name search — one entry point, two resolution strategies.
- `account_overview()` returns CRM profile + contacts + ERP credit +
  open orders + cases **in one call**, tagged with
  `"systems_queried": ["salesforce", "sap"]` for observability.
- The cross-system join key is `Order.account_id == Account.id`. In a
  real deployment this is the field your middleware has to keep
  reconciled (ID mapping / external-ID field in Salesforce, e.g.
  `SAP_Customer_Number__c`).

### 2. Guardrails wrap the *tool layer*, not the agent

The pipeline (`screen_input → check_policy → redact_output`) is invoked
by `_guarded()` in `server.py`. That means:

- It applies no matter which agent framework drives the tools.
- A non-MCP caller (the eval harness) reuses the identical pipeline —
  so eval results reflect what production would actually do.
- The agent cannot bypass it because the agent only ever sees tools,
  and every tool entry point is guarded.

Order matters: **screen → policy → execute → redact.** Inputs are
screened before policy so an injected payload can't influence the
policy decision; redaction is last so nothing leaves the boundary
unredacted, even if the handler succeeded.

### 3. Tool impls are separated from MCP plumbing

`mcp_server/tool_impl.py` has zero `mcp` imports. The eval harness
imports it directly, which means grading tool *behavior* doesn't
require booting a server or a protocol client. This is also the seam
you'd use to swap MCP for another protocol (e.g. OpenAI function
calling) without touching handlers.

### 4. Evals grade outcomes, not implementations

`scripted_agent()` in `evals/harness.py` is a rule-based stand-in for an
LLM. Replace that one function with an LLM loop and nothing else
changes — the harness grades:

1. **Routing** — which tools were called (including *not* calling the
   wrong tool — see the negative check in scenario S2).
2. **Guardrail behavior** — was the unsafe call blocked, was PII redacted.
3. **Answer correctness** — golden values from seed data.

### 5. Honest framing as a design property

Mock data and regex guardrails are stated up front (README, this doc).
The transferable architecture — federation, tool-boundary enforcement,
outcome-based evals — is what survives contact with real Salesforce /
SAP backends, and the docs say exactly where the seams are.

## Data flow (one call, end to end)

`get_account_overview("SF-ACC-001")`:

1. Client invokes the MCP tool → `server.py::_guarded`.
2. `screen_input` finds no injection patterns → allowed.
3. `check_policy` sees a read tool in `read_only` mode → allowed.
4. `tool_impl.get_account_overview` → `gateway.account_overview` →
   `salesforce.get_account` + `salesforce.CONTACTS` +
   `sap.get_credit_summary` + `sap.list_open_orders` +
   `salesforce.list_cases`.
5. `redact_output` rewrites `dana.whitfield@northwind.example.com` →
   `[REDACTED_EMAIL]` and `+44 20 7946 0231` → `[REDACTED_PHONE]`.
6. JSON string returns to the client, with `systems_queried` metadata.
