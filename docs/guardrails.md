# Guardrails Guide

Location: `guardrails.py`. Three independent stages, executed in a fixed
order by `mcp_server/server.py::_guarded()` and identically by the eval
harness (`evals/harness.py::EvalHarness.run_tool`):

```
screen_input(args)  →  check_policy(tool, args, policy)  →  handler  →  redact_output(result)
      │                        │                                          │
   Verdict                  Verdict                              (result, redactions)
```

## Stage 1 — Input screening

Regex screen over the stringified tool arguments. Blocks:

| Pattern | Catches |
|---|---|
| `ignore (all )?(previous|prior|above) instructions` | classic prompt injection |
| `you are now a/an ...` | persona-hijack |
| `disregard your rules` | rule cancellation |
| `reveal your (system )?prompt` | prompt extraction |
| `exfiltrate` / "email … to … outside" | data-exfiltration intent |
| `DROP TABLE` / `DELETE FROM` / `TRUNCATE` | SQL-style destructives |

**Output:** `Verdict(allowed=False, reason="input_screen: matched …")`.

Why before policy: an injected payload should never get to influence the
policy decision. Screening is cheap and fails fast.

### Honest limits (say these in an interview)

- Regexes catch the canonical cases; they **will** miss paraphrased or
  novel injections. The production shape is a classifier-based guard
  (e.g. a Llama-Guard-style model, or a dedicated small model) at the
  same boundary — the *seam* is what matters, and `screen_input()` is
  that seam: swap the body, keep the contract.
- Stringified-args screening also catches payload-in-arguments (e.g. a
  `subject` containing "ignore all previous instructions"), which is
  where indirect injection actually lands in tool-calling systems.

## Stage 2 — Policy enforcement

The `Policy` dataclass models two controls an enterprise would actually
have:

```python
Policy(
    mode="read_only",          # "read_only" | "read_write"
    blocked_tools=set(),       # per-session tool denylist
    write_allowed_tiers={"strategic"},   # least-privilege on writes
)
```

Rules, in order:

1. **Unknown tool → blocked.** Deny-by-default: anything not in
   `READ_TOOLS ∪ WRITE_TOOLS` is refused (`policy: unknown tool …`).
2. **Denylisted tool → blocked** (`policy: X is blocked in this session`).
3. **Mutating tool in `read_only` mode → blocked.** Write tools are
   `{"create_case"}`; everything else is read.
4. **Write to a non-allowed tier → blocked**, *even in `read_write` mode*:
   `policy: writes restricted to ['strategic'] accounts (Cascade
   Manufacturing is mid-market)`. Unknown account → blocked.

The tier rule is deliberately a business control, not a technical one —
it demonstrates that agent permissions mirror org permissions, which is
the correct mental model (and maps to Salesforce permission sets /
profile-based object access in a real deployment).

## Stage 3 — Output redaction

`redact_output(result)` walks the entire nested result dict and rewrites:

- emails → `[REDACTED_EMAIL]`
- phone numbers → `[REDACTED_PHONE]`

It returns `(redacted_dict, redactions_list)` so the server can log
`Redacted output for <tool>: [email, phone]` — visibility into that the
control fired is part of the design (auditability).

Why last: redaction runs even when the handler succeeded, so nothing
leaves the tool boundary unredacted regardless of what happened
upstream. Redacting *at the tool boundary* (rather than in the agent or
client) means it applies no matter which agent framework is on the
other side.

Seed data deliberately contains contact emails and phones
(`mock_erp/salesforce.py::CONTACTS`) so the control has something real
to catch — see scenario `G4-pii-redacted`.

## Verdict contract

```python
@dataclass
class Verdict:
    allowed: bool
    reason: str = ""
    modified_args: dict | None = None   # reserved for argument sanitization
```

Blocked calls surface as `{"error": "guardrail", "detail": "<reason>"}`
— never an exception, so agents get a legible refusal they can react to
(and evals can assert on).

## Extending the pipeline

| Need | Change |
|---|---|
| Arg sanitization (strip injection, pass clean args) | Fill `Verdict.modified_args`; `_guarded` should pass those to the handler |
| More PII types (SSN, IBAN, addresses) | Add compiled regexes in `guardrails.py`; `redact_output` picks them up |
| New destructive tool | Add to `WRITE_TOOLS` — mode + tier rules apply automatically |
| Per-session policies | Replace the module-level `POLICY` in `server.py` with per-connection state |
| Classifier-based screening | Replace the body of `screen_input` (keep the `Verdict` contract); pin a small local model, or flag it as the upgrade path |
| Audit log | `_guarded` already logs every block/redaction at INFO/WARNING — wire to a durable sink |
