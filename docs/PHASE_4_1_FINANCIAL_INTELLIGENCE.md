# Phase 4.1 — Financial Intelligence Engine

## Objective

Make IPÌLẸ̀'s existing governed assistant understand a household's current financial position using verified domain-service outputs. This phase extends the current architecture; it does not create a parallel ledger, calculation engine, or model-specific implementation.

## Implemented in this slice

- Added `financial_intelligence_context.py`, a read-only aggregator over the existing deterministic health and period-activity engines.
- Exposes the seven-component household financial health score with component weights, component points, inputs, label, and assessment period.
- Exposes current-period cash-flow facts: recognised income, expenses, giving, debt reduction, surplus, savings and investment activity.
- Derives a cash-flow status (positive, break-even, negative, or no recognised income) and surplus ratio when income is positive.
- Adds the allowlisted `get_financial_intelligence` assistant tool for owner/partner roles only.
- Keeps the tool read-only. It does not create financial snapshots, score records, allocation runs, ledger transactions, or alerts.
- Updates the Ask IPÌLẸ̀ workspace tool label and financial overview prompt.
- Adds tests for output provenance, deterministic source labels, no-write behaviour, and role restrictions.

## Source-of-truth rules

- Financial health comes from `compute_household_health` / `serialize_health`.
- Cash-flow activity comes from `gather_period_activity`.
- Safe-to-Spend remains calculated by the existing Safe-to-Spend engine and is returned through the existing financial context.
- The LLM explains verified values; it is not the authority for arithmetic, permissions, or financial state.
- Currency is the household base currency. All amounts are serialised through the existing money helpers.
- Assessment period and `as_of` date are included so the assistant can communicate data freshness.

## Security and operational boundaries

- The tool is in the static allowlist; arbitrary SQL, callables, URLs, or model-provided identifiers are not accepted.
- Only owner and partner roles see this aggregate household intelligence tool.
- Existing membership verification and role policy run before dispatch.
- The returned payload passes through the provider-context sanitizer.
- No production migration or production deployment is part of this phase.

## Validation gates

The implementation is not considered release-ready until CI proves:

1. Backend lint and the targeted assistant/health tests pass.
2. Full backend regression tests pass.
3. Frontend typecheck and relevant frontend tests pass.
4. Tool catalogue excludes the new aggregate tool for member, viewer and advisor roles.
5. Read-only test proves no FinancialScore row is created by tool execution.
6. Staging API exposes the tool and answers health/cash-flow questions with correct household currency and period.
7. Production remains on its current pinned deployment until a separately approved release.

## Known scope boundary

This slice supplies a reliable current-period cash-flow and health context to the existing conversational runtime. It does not claim to deliver multi-month predictive cash-flow forecasting, a trained risk model, or autonomous financial actions. Those belong to subsequent implementation milestones and must reuse the same deterministic, permissioned architecture.
