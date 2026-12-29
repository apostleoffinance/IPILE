# Phase 4.2 and 4.3 — Predictive Intelligence and Proactive Monitoring

**Implementation branch:** `feat/phase-4-2-4-3-predictive-proactive-intelligence`  
**Status:** Implementation submitted for CI and staging acceptance  
**Database migration:** None required; the work reuses existing forecast, simulation, alert, notification and scheduler-tick records.

## 1. Scope and architecture

These phases extend the deployed deterministic financial engines. They do not create a second financial ledger or an AI-owned calculation path.

```text
Household-scoped ledger + configured plans
              |
              +--> Cash-flow forecast / Safe-to-Spend
              |       |
              |       +--> Forecast intelligence, evidence and recommendations
              |       +--> 30-day scheduled risk monitoring
              |
              +--> Transaction pattern engine
              |       +--> Recurring income/expense patterns
              |       +--> Unusually large same-payee transactions
              |
              +--> Budget and obligation engines
              |       +--> Budget threshold / overspend / pace alerts
              |       +--> Underfunded obligation / upcoming payment alerts
              |
              +--> Existing scenario simulator
                      +--> Savings, emergency-fund, investment and net-worth paths
                      +--> Baseline versus what-if comparisons
              |
              v
        Deduplicated household alerts
              |
              +--> In-app notification inbox
              +--> Weekly and monthly household summaries
```

All calculations remain Decimal-based and deterministic. The forecast and simulation engines are read-only with respect to live transactions, account balances, allocations, recurring templates and obligations. Alerts and summaries are household-scoped and advisory.

## 2. Phase 4.2 — Predictive Intelligence

### 2.1 Cash-flow projection horizons

- Forecast UI and API support 30, 60 and 90 days, in addition to existing 7, 180 and 365-day horizons.
- The dated forecast uses only recorded recurring transactions, obligations and dated contribution agreements.
- Cash and Safe-to-Spend remain separate measures.
- Outflows are ordered before inflows on the same date.
- Undated income run-rates and monthly reserve rules are not assigned fabricated dates.
- Forecast coverage, exclusions, possible duplicate modelling and foreign-currency limitations remain visible.

### 2.2 Income and expense patterns

The existing transaction-pattern engine remains the source of historical pattern findings:

- Recurring income and expenses require at least three dated observations and consistent cadence.
- Same-day observations are collapsed to avoid duplicate deliveries fabricating recurrence.
- Unusually large spending is compared with the same payee, account, currency, direction and category.
- At least four prior observations are required for an anomaly comparison.
- Personal-scope transactions are excluded from household-level intelligence.
- Signals are advisory; they do not create recurring templates, block payments or label a transaction as fraud.

### 2.3 Upcoming obligations and liquidity risk

The deterministic forecast intelligence engine evaluates:

- Projected Safe-to-Spend funding shortfalls.
- Minimum-buffer breaches.
- Outflow and obligation concentration.
- Income-timing dependencies.
- Forecast coverage limitations.

Findings retain stable references, source evidence, confidence and explicit limitations. Recommendations remain suggestions requiring a household decision; they are never executed.

### 2.4 Savings and investment projections

The existing long-range household simulator is reused rather than duplicating its calculations. It already compares scenario and baseline paths for cash, emergency savings, investments, debt and net worth, with bounded user-entered assumptions for income growth, expense inflation and investment returns. The 12-, 36-, 60- and 120-month horizons are scenario projections, not promised returns or guaranteed outcomes.

### 2.5 What-if financial simulations

The existing `POST /api/v1/simulations` flow and Simulator screen remain the scenario interface. Scenario assumptions include income/contribution changes, category and obligation stress, unexpected expenses, debt strategy and extra payments, plus investment-return assumptions. The engine uses a cloned household state and verifies that live account balances are unchanged.

### 2.6 Personalized recommendations

Recommendations continue to be selected by deterministic forecast rule codes and linked evidence. They are read-only, require explicit household judgement and contain no automated payment, transfer, borrowing, liquidation or investment execution.

## 3. Phase 4.3 — Proactive Monitoring and Alerts

### 3.1 Forecast-risk monitoring

Daily automation and recognized-income automation now run a 30-day forecast intelligence pass and persist selected material risks:

- Forecast Safe-to-Spend shortfall — critical.
- Minimum Safe-to-Spend buffer breach — warning.
- Shortfall dependent on a later expected inflow — warning.
- Projected liquid cash below the configured reserve — warning; below zero — critical.
- Recorded obligations and recurring outflows due within seven days — informational or warning based on proximity.

The low-liquid-cash alert is deliberately separate from Safe-to-Spend: protected cash, commitments and the configured buffer mean these values are not interchangeable.

Forecast alerts are deduplicated by household, rule, entity and period. Stale alerts are resolved and unread linked notifications are marked read. A read alert is not silently reopened.

### 3.2 Cash-flow deterioration

The monitoring engine compares the last three complete calendar months of shared, cleared/reconciled transactions in the household base currency. It creates a warning only when net cash flow declines in both month-to-month comparisons and the latest complete month is negative. Every month must contain at least one eligible, verified base-currency transaction; missing transaction coverage is not interpreted as a zero-value month and does not clear an existing alert.

Transfers and personal transactions are excluded. Transactions without a verified conversion into the household base currency are not mixed into the comparison.

### 3.3 Budget deviation

Existing 80% utilization and overspend alerts remain in place. A new projected-pace warning is added for active budgets:

- At least three days of the budget period must have elapsed.
- Actual category spend must still be below its allocation.
- The linear period-end projection must exceed 110% of the allocation.
- The alert is resolved when the pace no longer indicates a projected overrun.

The 10% tolerance is an explicit noise-control policy, not a financial guarantee.

### 3.4 Existing unusual-spending and recurring alerts

Recurring-payment upcoming/missed signals and unusually large transaction alerts continue to use the historical transaction-pattern engine. Their evidence constraints and personal-transaction exclusions are unchanged.

### 3.5 Scheduled household summaries

Daily household-local automation creates:

- A weekly in-app summary on Monday, covering the preceding seven complete days.
- A monthly in-app summary on the first calendar day, covering the previous complete month.

Each summary reports recorded shared income, outflows, net cash flow and current Safe-to-Spend. It does not claim to include unrecorded cash activity or unverified foreign-currency transactions.

Summary creation is idempotent through the existing `scheduler_ticks` unique household/type/period key. The existing Inbox displays these notifications; no external email/SMS delivery is implied.

### 3.6 Personalized financial insights

The Inbox and Insights experience combines household-specific budget, obligation, recurring-payment, anomaly and forecast-risk alerts. Each signal is based on the household's own ledger and configured commitments; no founding-household categories or rules are hardcoded.

## 4. API and operational behaviour

- Existing authenticated owner/partner permissions remain in force for household forecast intelligence and financial summaries.
- The daily cron endpoint continues to require the configured scheduler secret.
- The scheduler uses each household's configured timezone to determine the local calendar day.
- The existing in-app notification read workflow is reused.
- No new provider permissions, external delivery secrets, schema migration or financial execution capability is introduced.
- Forecast monitoring runs from daily and recognized-income automation, and refreshes after shared transaction create/update/void and imported-ledger commits; manual daily automation remains available in the Inbox.

## 5. Acceptance checklist

- [ ] Backend lint and full pytest suite pass.
- [ ] Frontend typecheck, tests and production build pass.
- [ ] 30/60/90-day forecasts return the correct end date and deterministic values.
- [ ] Forecast intelligence evidence and recommendation references resolve.
- [ ] Long-range scenario results compare against a same-horizon baseline.
- [ ] Simulation does not change live balances or ledger records.
- [ ] Cash-flow deterioration uses three complete months and verified base-currency amounts.
- [ ] Budget pace warning is deduplicated and resolves when the projected overrun clears.
- [ ] Forecast shortfall, low-liquidity and upcoming-payment alerts are household-scoped and deduplicated.
- [ ] Weekly/monthly summaries are generated once per household period.
- [ ] Cross-household access and owner/partner role boundaries remain enforced.
- [ ] Authenticated staging acceptance confirms the scheduled cron, notification inbox and forecast UI on the reviewed commit.

Do not mark the phases complete or claim production readiness until CI and authenticated staging acceptance are evidenced. Production deployment remains a separately authorised release.
