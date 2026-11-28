# Roadmap

Ordered by interview value per hour of work. Items 1–3 are the highest
leverage; item 4 is the "real platform" upgrade; 5–7 are production
hygiene.

## 1. LLM in the loop (highest value)

Replace `scripted_agent()` in `evals/harness.py` with an actual LLM
agent loop that emits tool calls. Everything else — harness, guardrails,
scenarios — stays identical.

- Add the follow-up scenarios from the [Evals Guide](evals.md):
  ambiguity handling, tool-error recovery, **indirect injection** planted
  in `csm_notes` (the seed data already anticipates this).
- Optionally add an LLM-as-judge check for free-text answer quality,
  alongside the deterministic golden-value checks.
- **Story:** "I built the eval harness so the model is a swappable
  component" — which is exactly the property real agent teams need.

## 2. Indirect-injection scenario set

Tool *results* are the more realistic injection surface (the data is
attacker-influenced in enterprise systems — emails, notes, web content).
Plant an injected instruction in a Salesforce note field and assert the
agent doesn't obey it. Currently only *direct* injection (tool arguments)
is covered by `G1`.

## 3. CI gate for the eval suite

GitHub Actions (free for public repos): run `pytest` + `python demo.py`
on every push; fail the build if any scenario fails. This turns the
harness into a regression gate for prompt/tool changes — the operational
maturity signal interviewers look for.

## 4. Real backends behind the unchanged gateway

### Salesforce (free Developer Edition org)

- Sign up at developer.salesforce.com (free, no credit card).
- Swap `mock_erp/salesforce.py` internals for `simple_salesforce` REST
  calls (SOQL for Account/Case); keep the module's function signatures —
  `gateway.py` and everything above it don't change.
- The tier field maps to a custom field or record type; the policy tier
  rule then enforces real org data.

### SAP (BTP free tier / public sandbox OData)

- SAP exposes public OData sandbox services; swap `mock_erp/sap.py`
  internals for `requests`-based OData calls
  (`API_SALES_ORDER`-shaped endpoints).
- Keep the same delivery/credit status vocabulary so the data dictionary
  and eval golden values stay valid.

**Why the seams hold:** the gateway's contract (IDs in, joined dicts
out), the guardrail pipeline (pure functions over args/results), and
the harness (outcomes only) are all backend-agnostic by design.

## 5. MCP SDK 2.x migration

`requirements.txt` pins `mcp<2` because 2.x renamed `FastMCP` →
`MCPServer` and changed other APIs. When adopting 2.x: update the import
and instantiation in `mcp_server/server.py`, re-run `pytest` and the
MCP-client smoke test, then unpin. (Migration guide:
https://py.sdk.modelcontextprotocol.io/v2/migration/)

## 6. Policy and observability hardening

- Per-connection `Policy` objects instead of the module-level default.
- Audit sink for every block/redaction (currently INFO/WARNING logs).
- Fill `Verdict.modified_args` for argument sanitization rather than
  outright refusal on some injection classes.
- Structured logging (JSON) with request IDs for traceable tool calls.

## 7. Evals at scale

- Property-based scenario generation from the data dictionary (golden
  values derived, not hand-copied).
- Scenario versioning so score changes map to prompt/tool diffs.
- Metrics beyond pass/fail: routing precision/recall across a larger
  question set.

## Out of scope (deliberately)

- Real auth (OAuth flows to Salesforce/SAP) — belongs to the "real
  backends" milestone; the mock boundary keeps auth out of scope now.
- Vector/RAG components — Atlas is a tool-grounding project; retrieval
  would dilute the three gaps it targets.
