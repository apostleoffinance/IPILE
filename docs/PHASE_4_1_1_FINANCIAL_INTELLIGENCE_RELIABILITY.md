# Phase 4.1.1 — Financial Intelligence Reliability & Simulation

## Scope

This patch makes high-confidence financial question routing deterministic before language-model generation, improves the financial-health payload, preserves the complete Safe-to-Spend breakdown, and adds a non-persisting Safe-to-Spend scenario tool.

## Intent routing

The runtime prefetches the appropriate allowlisted tool for high-confidence intents:
- Financial health score, assessment coverage, health components, and contributing factors → `get_financial_health`.
- Current Safe-to-Spend → `get_safe_to_spend`.
- Hypothetical income or expense with a parseable amount → `simulate_safe_to_spend`.
- Cash-flow questions → `get_financial_intelligence`.
- Commitments, bills, mandatory allocations, or savings contributions → obligations, Safe-to-Spend, allocation rules, and savings/goal tools for owner/partner roles.

Prefetch uses the same membership checks, role restrictions, privacy sanitization, bounded payload size, and read-only tool executor as provider-requested calls. The provider receives a valid assistant tool-call/tool-result message pair, so it can explain the verified result rather than choose an unrelated tool.

## Financial health

The dedicated tool returns the deterministic score, label, assessment period, all component weights and points, statuses, reasons, input provenance, and assessment coverage. Coverage is explicitly defined as assessed applicable weight divided by assessed applicable weight plus insufficient-data weight. Not-applicable criteria are excluded; coverage is not a measure of the percentage of household accounts, transactions, or all finances reviewed.

If a draft answer fails the absence-claim guard while answering a health question, the runtime can render a grounded health summary directly from the verified health result.

## Safe-to-Spend simulation

`simulate_safe_to_spend` accepts a strict `scenario_type` (`expense` or `income`) and a non-negative decimal amount. It computes a one-off hypothetical adjustment to current deterministic Safe-to-Spend, explicitly states that existing obligations, pending transactions and protections remain unchanged, and returns `read_only=true` and `persisted=false`. It does not create transactions, allocations, or financial records.

## Safety

- No SQL, arbitrary tools, model-provided identifiers, or write actions are introduced.
- Hypothetical values are bounded and validated as finite decimals.
- Owner/partner restrictions remain in force for health, Safe-to-Spend, and simulation tools.
- Tool prefetch is bounded; provider-requested follow-up tools remain subject to the existing execution limits.
- Missing, unavailable, not-applicable, and verified-zero values remain distinct.

## Validation

Tests added for deterministic intent routing, prefetch message construction, dedicated health metadata, Safe-to-Spend simulation arithmetic, rejection of invalid arguments, and non-persistence. Run the backend assistant and health suites plus frontend typecheck/build before merging.


## Voice-test corrective follow-up

Voice testing identified additional reliability requirements:
- Parse spoken monetary scales before invoking the simulator, including digit and common word forms with thousand/million/billion multipliers. In a hypothetical financial scenario, the common transcription "1 millionaire" is treated as one million, not one.
- Pending outbound transaction questions route to Safe-to-Spend and answer from the exact `pending_outbound_transactions` field.
- Direct requests for the complete Safe-to-Spend calculation return every component supplied by the engine, including explicit zero values and the 90-day horizon fields.
- Provisional financial-health scores must be qualified in the opening sentence; the category label must not imply a complete assessment when insufficient-data weight remains.
- Direct evidence questions use deterministic tool results rather than allowing the language model to omit or misstate a returned component.

Additional regression coverage is in `tests/test_assistant_orchestration.py`. These tests still require execution in CI before release.
