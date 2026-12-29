# Phase 4.1.4 — Pure Forecast Intelligence Engine

**Status:** Initial deterministic engine implementation complete on feature branch. Runtime integration and acceptance remain pending.

## Implemented in this increment

### 1. Complete private forecast-analysis input

`app.services.cash_flow_forecast.build_cash_flow_forecast_analysis_input` reuses the existing forecast calculation path and returns the complete generated event sequence. The public `build_cash_flow_forecast` response remains capped at 500 timeline entries and retains its existing response fields. The private input marks its own timeline as complete and records whether the public projection would have been truncated.

This is an internal service contract. It must not be returned from an HTTP endpoint or passed raw to an external model.

### 2. Pure validation and analysis service

`app.services.forecast_intelligence` contains no SQLAlchemy dependency, database session, network call, or persistence operation.

It validates:
- source engine and supported horizon;
- currency syntax and date range;
- decimal-string monetary values, finite amounts and two-decimal precision;
- complete timeline and exact event count;
- event kind/source pairing and signed cash delta;
- deterministic date, outflow-before-inflow and label ordering;
- read-only/non-persisted forecast markers;
- minimum-buffer, funding-shortfall and event-level projection flags;
- coverage booleans and foreign-currency exclusion structure.

It emits versioned `forecast_intelligence.v1` output with summary, coverage, risk findings, evidence references and explicit read-only markers.

### 3. Deterministic risk findings

Implemented rule codes:
- `FUNDING_SHORTFALL_V1`
- `MINIMUM_BUFFER_BREACH_V1`
- `DATED_OUTFLOW_PRESSURE_V1`
- `OBLIGATION_CONCENTRATION_V1`
- `INCOME_TIMING_DEPENDENCY_V1`
- `FORECAST_COVERAGE_LIMITATION_V1`

Same-day concentration is descriptive only; no unapproved materiality threshold is used. Income-timing dependency is emitted only where an outflow takes projected Safe-to-Spend below zero before a later dated/expected inflow. Funding shortfall and minimum-buffer breach remain distinct.

Historical trend rules are intentionally not emitted because the current monthly forecast rows are projections, not historical actuals. Recommendations are also not emitted in this engine increment; they are a subsequent policy step.

### 4. Evidence and privacy

- Event evidence references are deterministic hashes over safe forecast coordinates and do not contain database IDs or free-form labels.
- Every risk's evidence references resolve to returned evidence.
- Provider-facing keys avoid the existing sanitizer's blocked `description` and `*_id` names.
- Risk references use `risk_ref`, not `risk_id`, because the sanitizer removes keys ending in `_id`.
- Monetary evidence always carries currency and measure.
- Horizon minima do not receive fabricated event dates.

### 5. Tests added

- Determinism and read-only output.
- Funding shortfall and minimum-buffer distinction.
- Same-day outflow and obligation concentration.
- Income timing dependency.
- Coverage exclusions and duplicate-modelling warnings.
- Invalid source, currency, horizon, date, money, event kind/source, cash delta and event ordering.
- Evidence reference integrity and privacy sanitizer compatibility.
- Private builder retains more than 500 events while public forecast remains capped at 500.

## Not implemented in this increment

- Assistant tool registration/routing.
- Provider payload selection and 12,000-byte budget enforcement.
- Frontend insight types/cards.
- Historical actuals trend engine.
- Recommendation engine.
- Phase 4.2 proactive monitoring, persistence or notifications.

## Acceptance status

The tests are committed but have not yet been executed in a repository CI or local environment for this increment. Do not mark them passing until a manual CI run reports successful jobs. No schema or migration change is required by this pure service increment. No deployment is included. Phase 4.1.3 acceptance remains a separate release gate.
