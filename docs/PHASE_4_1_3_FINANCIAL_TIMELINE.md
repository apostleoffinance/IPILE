# Phase 4.1.3 — Financial Timeline & Cash-Flow Forecasting

## Purpose

Provide a deterministic, read-only household cash-flow forecast that distinguishes actual liquid cash from Safe-to-Spend and shows dated events in chronological order.

## API

- `GET /api/v1/cash-flow/forecast?horizon_days=7|30|60|90|180|365`
- Owner/partner household roles only.
- Uses the authenticated household context; callers cannot supply household IDs.
- No database writes or schema migration.

## Included dated events

1. Active shared-account recurring income, expense and giving templates.
2. Unfunded active obligation occurrences and generated obligation schedules.
3. Outstanding household contribution agreement schedule rows in the household base currency.

Recurring templates whose next date is stale are advanced to the next future occurrence within the forecast horizon. Outflows are ordered before inflows on the same date as a conservative assumption.

## Financial definitions

- **Projected cash:** current liquid cash plus dated cash-flow events.
- **Projected Safe-to-Spend:** current deterministic Safe-to-Spend plus dated events.
- **After minimum buffer:** projected Safe-to-Spend less the configured household minimum buffer.
- **Funding shortfall:** the raw projected Safe-to-Spend falls below zero.
- **Minimum-buffer breach:** raw projected Safe-to-Spend falls below the household minimum buffer.

These measures are not net worth and are not a guarantee of future liquidity.

## Explicit exclusions and safeguards

- Undated expected-income run-rates are shown as excluded context; no pay dates are invented.
- Undated monthly allocations and sinking-fund reserve rules are surfaced as context, not arbitrarily placed on the timeline.
- Future one-off income without a recorded date is not projected.
- Foreign-currency contribution schedules are excluded from base-currency totals unless a verified conversion is available.
- A recurring expense and an obligation can describe the same payment. Potential overlap is disclosed for review rather than silently assumed away.
- Contribution agreements and recurring income templates can also overlap; users should avoid representing the same expected receipt twice.
- Timeline responses are bounded at 500 events. Event totals and monthly rollups use the full event set.
- All money calculations use Decimal and household base-currency conversion rules.

## Assistant integration

The allowlisted `get_cash_flow_forecast` tool is available to owners and partners. High-confidence forecast questions are routed to it before model completion. Deterministic fallback answers preserve the distinction between cash, Safe-to-Spend, buffer-adjusted spendable balance, horizon and exclusions.

## Release acceptance

- Verify 7/30/90/180/365-day horizons.
- Verify recurring income, recurring expenses, giving, obligations and contribution agreements.
- Verify stale recurring schedules advance without inventing a one-off payment.
- Verify same-day outflows precede inflows.
- Verify month-end and year-boundary recurrence.
- Verify protected cash, pending transactions, due-today obligations and minimum buffer are not double-counted.
- Verify duplicate modelling warnings and foreign-currency exclusions.
- Verify viewer/member roles cannot access owner/partner forecast data.
- Verify API and Assistant forecasts are read-only and do not change transaction, obligation or recurring-template counts.
- Run backend tests, frontend typecheck, frontend tests and production build before release.
