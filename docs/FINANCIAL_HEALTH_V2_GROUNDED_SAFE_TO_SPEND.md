# Financial Health v2 and Grounded Safe-to-Spend

## Financial health scoring policy

The seven health dimensions retain their published weights (20/20/15/15/10/10/10).

Each component has one of three statuses:

- `assessed`: sufficient inputs exist; its earned points and weight contribute to the normalized score.
- `not_applicable`: the household has no criterion to assess in this dimension (for example, no obligations scheduled in the next 90 days, no savings plan, or no active budget categories). It earns no points and its weight is excluded from the denominator.
- `insufficient_data`: the criterion is relevant but the inputs needed to assess it are missing (for example, no positive recognized income for cash-flow assessment, or no monthly essential-expense baseline for emergency readiness). It earns no points and is excluded from the score denominator, but reduces assessment coverage.

The displayed score is the weighted average of assessed, applicable components, normalized to 100. The response separately reports applicable weight, not-applicable weight, insufficient-data weight, assessment coverage, and whether the result is complete or provisional. A provisional score must never be presented as a complete household assessment.

Assessment coverage is the share of relevant weight that could actually be assessed:

`applicable_weight / (applicable_weight + insufficient_data_weight) * 100`.

Not-applicable weight is excluded from that coverage denominator. A 100 score with provisional status is not a perfect complete score; it means the assessed dimensions scored 100 while some relevant dimensions remain unassessed.

## Safe-to-Spend transparency

The existing `compute_safe_to_spend` remains the sole calculation authority. The owner/partner-only `get_safe_to_spend` tool now returns:

- current, current-period, and 90-day forecast Safe-to-Spend;
- liquid cash, remaining expected income and expected contributions;
- due/overdue commitments, upcoming bills and sinking-fund requirements;
- protected savings and, separately, protected cash actually deducted from current spendable cash;
- remaining mandatory allocations and future unfunded obligations for the current period;
- 90-day unfunded obligations, sinking-fund requirements and upcoming bills;
- pending outbound transactions;
- calculation formulas, currency, as-of date and period boundaries.

Expected income and contributions are forecast inputs, not current cash. Protected savings is not necessarily the same as protected cash deducted from spendable accounts; both are disclosed separately. No duplicate calculation is introduced.

## Assistant grounding rules

The assistant must not convert absent or unavailable data into a zero or a claim that no records exist. It must distinguish explicit zero, not applicable, insufficient data, and unavailable information. It must not equate cash or Safe-to-Spend with assets or net worth. For Safe-to-Spend explanations it must use the deterministic breakdown and formulas returned by the domain service.

All tools remain read-only. The detailed Safe-to-Spend tool remains restricted to owner/partner roles under the existing membership and privacy checks.
