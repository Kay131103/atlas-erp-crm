# MCP Tool Reference

Server name: `atlas-erp-crm`. Transport: stdio. All tools take and
return JSON-serializable values; results are JSON strings.

Every tool passes through the same pipeline:
**input screen → policy check → handler → output redaction.**
A blocked call never raises — it returns:

```json
{"error": "guardrail", "detail": "<why>"}
```

Default policy: `Policy()` = `read_only` mode, nothing blocked, writes
allowed only for `strategic`-tier accounts (moot in read-only mode).

---

## Read tools

### `search_accounts(query: str)`

Find accounts by substring match on name, industry, or region.

- **Args:** `query` — free text, e.g. `"Northwind"`, `"Logistics"`, `"EMEA"`.
- **Returns:** `{"query", "count", "accounts": [Account...]}`.
- **Guardrails:** input screened (injection attempts blocked).

### `get_account_overview(account_id: str)`

Cross-system account view — the flagship tool. One call joins:

| Section | Source |
|---|---|
| `account` | Salesforce side (profile, tier, CSM notes) |
| `contacts` | Salesforce side — **PII redacted** (emails/phones) |
| `credit` | SAP side (limit, exposure, utilization, `at_risk` flag) |
| `open_orders` | SAP side (open/shipped orders with lines) |
| `cases` | Salesforce side |
| `systems_queried` | Observability metadata: `["salesforce", "sap"]` |

- **Errors:** `{"error": "not_found", "account_id": ...}` for unknown IDs.
- **Interview note:** this is the tool that proves federation — the
  caller supplies one ID and never learns which backend owns what.

### `list_open_orders(account_id: str)`

Open/shipped sales orders for one account, from the SAP side.
Returns `{"account_id", "open_orders": [Order...]}` with order lines.

### `get_delivery_status(order_id: str)`

Delivery status, carrier, and order state for one SAP sales order.
Returns `{"order_id", "delivery_status", "carrier", "order_status"}`.
Errors: `not_found` for unknown order IDs.

### `get_credit_summary(account_id: str)`

Credit limit, exposure, utilization %, and `at_risk` (≥ 85%).
Returns `{"account_id", "credit_limit_usd", "exposure_usd",
"utilization_pct", "at_risk"}`.

### `list_at_risk_accounts()`

No args. Accounts over 85% credit utilization — a business-style query
that the gateway answers by joining SAP credit data with CRM tier/case
counts. Returns `{"count", "accounts": [...]}`.

---

## Write tool (restricted)

### `create_case(account_id: str, subject: str, priority: str = "normal")`

Creates a support case on the Salesforce side.

Blocked unless **both** hold:

1. Session mode is `read_write` (default is `read_only` → always blocked).
2. The account's tier is in `Policy.write_allowed_tiers` (default:
   `{"strategic"}` — only `SF-ACC-001` qualifies).

Refusal examples:

```
policy: mode=read_only blocks mutating tool create_case
policy: writes restricted to ['strategic'] accounts (Cascade Manufacturing is mid-market)
```

On success, the case gets a new ID (`SF-CS-5004+`) and the account's
`open_cases` count increments. See [Data Dictionary](data-dictionary.md)
for reset semantics.

---

## Adding a tool (checklist)

1. Implement the handler in `mcp_server/tool_impl.py` (no MCP imports).
2. Register it in `tool_impl.HANDLERS`.
3. Add it to `READ_TOOLS` or `WRITE_TOOLS` in `guardrails.py`.
4. Add the `@mcp.tool()` wrapper in `mcp_server/server.py` (thin — just
   `_guarded(...)`).
5. Write a routing scenario + golden-answer checks in
   `evals/scenarios.py`; add a unit test in `tests/`.
6. Update this doc and the [Data Dictionary](data-dictionary.md) if it
   touches new entities.

Steps 1–2 keep handlers server-free (so evals stay cheap); steps 3–4
are the guardrail boundary — a tool that skips them is a review blocker.
