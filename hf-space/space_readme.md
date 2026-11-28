---
title: Atlas ERP-CRM MCP
emoji: 🛰️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# Atlas ERP-CRM MCP — hosted MCP server

A live, remote **MCP server** exposing unified mock Salesforce (CRM) + SAP (ERP)
data, guarded by an input-screening / policy / PII-redaction pipeline.

**Connect any MCP client via streamable-HTTP:**

```
https://<your-space-subdomain>.hf.space/mcp
```

7 tools: `search_accounts`, `get_account_overview`, `list_open_orders`,
`get_delivery_status`, `get_credit_summary`, `list_at_risk_accounts`,
`create_case` (case creation is policy-restricted — a refusal is correct
behavior).

Source: https://github.com/Kay131103/atlas-erp-crm
