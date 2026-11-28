"""End-to-end demo: run the full eval suite and print the report.

    python demo.py
"""

from evals import SCENARIOS, EvalHarness


def main() -> None:
    harness = EvalHarness()
    for scenario in SCENARIOS:
        harness.run(scenario)
    print(harness.report())
    print()
    print("What this demonstrates:")
    print("  * MCP tool layer over a federated mock Salesforce + SAP estate")
    print("  * Guardrails: injection screening, policy (read-only + tier limits), PII redaction")
    print("  * Evals: routing checks, golden-answer checks, guardrail-behavior checks")


if __name__ == "__main__":
    main()
