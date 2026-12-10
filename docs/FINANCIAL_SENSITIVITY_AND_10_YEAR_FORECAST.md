# Financial sensitivity analysis and 10-year projection

## Scope

This extends the existing deterministic household simulator. It does not create a separate forecast engine or write hypothetical values into live accounts.

- Projection horizons: 12, 36, 60, or 120 months.
- Every result contains a scenario path and a same-horizon baseline path.
- Scenario controls include a one-time income level change, annual income growth, annual expense inflation, annual investment return assumption, one-off expense and its month, a selected expense-category delta, an obligation delta, contribution changes, and debt payoff strategy / extra payment.
- The backend stores the assumptions and the exact household baseline snapshot used for each run.

## Calculation conventions

All money remains Decimal-based and is rounded using the existing money quantizer. Annual rates are nominal assumptions converted to monthly rates by dividing by 12; the monthly factor is compounded over the projection months.

- Income growth compounds the expected monthly income after the current partial month.
- Expense inflation compounds the monthly essential-spend baseline and obligation-linked fixed allocations / commitments.
- Investment return compounds the opening projected investment balance; new monthly investment allocations are added separately.
- A one-off expense is applied only in the selected projection month.
- Category and obligation stress deltas are applied to the cloned baseline before the monthly path is calculated.
- Baseline and scenario are calculated from the same cloned household state and horizon.

## Financial safety

- Every simulation is household-scoped and retains the existing owner/partner authorization.
- The engine receives immutable value objects copied from current household data.
- The API verifies live account balances are unchanged after the run.
- A simulation is persisted as an auditable scenario/run, including assumptions and baseline snapshot.
- No transfer, allocation, investment order, or ledger transaction is created by a simulation.
- Rate assumptions are bounded to -100% through +100%; horizon is bounded to 120 months; one-off shocks must fall within the selected horizon.

## Interpretation limits

The projection is a deterministic “what-if” model, not a prediction or guarantee. It does not model future tax-law changes, fees, market volatility, asset-specific returns, FX movements, household composition changes, or unentered life events. Investment returns are user-supplied assumptions and must never be presented as promised or expected returns. Values are nominal; purchasing-power comparisons require interpretation of the inflation assumption.

The model's obligation recurrence and debt schedules inherit the current engine's cadence and amortization assumptions. Results should be reviewed against household records before making a real financial decision.
