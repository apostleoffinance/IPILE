# IPÌLẸ̀ simulator visual results dashboard

## User experience

Simulation results are presented as a financial outlook dashboard rather than a long list of text-only yearly cards.

- Four headline metrics: projected net worth, projected cash, investments, and final-year surplus.
- Household health statuses: cash flow, obligations, emergency fund, and Safe to Spend.
- Net-worth trajectory compares the scenario and the same-horizon baseline.
- Income versus modeled expenses uses grouped bars.
- Financial composition tracks cash, emergency reserves, investments, and remaining debt.
- Household surplus shows the period's projected surplus.
- A year-end table remains available for exact checkpoint values.
- Monthly / yearly controls change the chart granularity.
- Compare / scenario / baseline controls change which projection path is shown.
- Scenario assumptions collapse after a result is generated so the result is the visual focus, while inputs remain editable.

## Chart data contract

The charts consume the persisted monthly simulation path and baseline path returned by the API. The frontend aggregates annual totals from those monthly rows and uses the final month in each year for balance checkpoints. It does not create an independent forecast.

Two explicit month fields are exposed by the backend:

- `expenses`: modeled monthly costs used by the simulation's surplus calculation: essential spending, one-off shock in its selected month, and debt payments.
- `debt_balance`: remaining debt after the month's amortization schedule. When no amortization schedule can run, the outstanding debt remains visible rather than being incorrectly shown as zero.

The yearly chart aggregates income, expenses and surplus across the months in each year. Cash, emergency reserves, investments, debt and net worth are year-end balances. The year-by-year table labels income, expenses and surplus as monthly run-rate values to distinguish them from annual chart totals.

## Interpretation and safeguards

The simulator remains deterministic and hypothetical. It does not post transactions, change account balances, or create investment orders. All values are nominal and depend on user-entered assumptions. The dashboard shows a flat-projection warning when the monthly path has no meaningful movement so static data is not mistaken for a dynamic forecast.

The `expenses` series is the modeled cost component used by the engine's surplus equation; it is not a bank-statement categorization or a full tax-adjusted household expense ledger. Users should verify inputs and review assumptions before acting.
