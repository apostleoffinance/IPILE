# Phase 4.1.4 — Forecast-aware Financial Intelligence Specification

**Status:** Design specification  
**Scope:** Read-only forecast interpretation and explainable recommendations  
**Depends on:** Phase 4.1.3 cash-flow forecast contract and acceptance closure  
**Out of scope:** Scheduled monitoring, notifications, autonomous actions, provider aggregation, investment advice, and financial-record writes

## 1. Purpose and product contract

Phase 4.1.4 turns deterministic cash-flow forecasts into structured, explainable household financial intelligence. It answers:

- What is projected to happen to household cash and Safe-to-Spend?
- Which dated events create pressure, and when?
- What patterns are visible in the forecast window?
- What could the household consider doing, based on verified evidence?

It does not claim that a projection is guaranteed, that all household finances are represented, or that an insight is a command. It does not create transactions, change recurring schedules, fund obligations, transfer money, or send notifications.

**Source-of-truth rule:** existing deterministic financial services own all monetary arithmetic. The intelligence layer classifies and describes their returned facts. The language model may explain those facts but must not calculate authoritative balances, risk amounts, dates, ratios, or trend values.

## 2. Architectural placement

```text
Authenticated household context
          |
          v
Existing deterministic engines
  - cash-flow forecast
  - Safe-to-Spend
  - financial health (only when explicitly requested/needed)
          |
          v
Forecast Intelligence service (new, pure/read-only)
  - input validation and normalization
  - coverage and assumption assessment
  - risk detection
  - trend extraction
  - evidence construction
  - recommendation-rule evaluation
  - confidence and severity assignment
          |
          +---------------------+
          |                     |
          v                     v
Governed assistant tool     Web/API presentation
  - explain findings          - insight cards
  - answer questions          - evidence and caveats
          |
          v
User-facing explanation
```

The new service should be a domain service, not a provider-specific AI module. It should accept already-authorized household context and a forecast result (or call the existing forecast builder from a thin orchestration boundary). It must not accept a household ID supplied by the model or client. Reuse the existing owner/partner authorization for forecast-level data.

Recommended future module boundary (names are proposals; confirm repository conventions before coding):

- `backend/app/services/forecast_intelligence.py`: deterministic analysis and serialization.
- `backend/tests/test_forecast_intelligence.py`: focused unit/service tests.
- Assistant tool integration in `assistant_tools.py`, with routing in `assistant_runtime.py`.
- API response/UI integration only after service contract and tests are stable.

Avoid adding a new database table in 4.1.4. Insights are derived, read-only results. Persistence, deduplication across scheduled runs and delivery state belong to Phase 4.2.

## 3. Input contract

The analysis input is the complete internal result of `build_cash_flow_forecast`, not the assistant's truncated 12-event provider payload. The API/assistant boundary may bound the serialized output after analysis.

Required forecast facts (validate presence and types; do not silently coerce malformed values):

| Field | Meaning | Required handling |
|---|---|---|
| `currency` | Household base currency | Preserve exactly; never combine currencies |
| `as_of` | Forecast calculation date | ISO date |
| `horizon_days` | Forecast horizon | One of 7, 30, 60, 90, 180, 365 |
| `opening_cash` | Starting liquid cash | Decimal string |
| `opening_safe_to_spend` | Starting current Safe-to-Spend | Decimal string |
| `projected_closing_cash` | End-of-horizon projected cash | Decimal string |
| `projected_closing_safe_to_spend` | End-of-horizon projected Safe-to-Spend | Decimal string |
| `lowest_projected_cash` | Minimum projected cash | Decimal string |
| `lowest_projected_safe_to_spend` | Minimum projected Safe-to-Spend | Decimal string |
| `lowest_projected_after_minimum_buffer` | Minimum buffer-adjusted spendable amount | Decimal string |
| `minimum_buffer` | Configured household cash buffer | Decimal string |
| `event_count` | Number of dated events | Non-negative integer |
| `timeline` | Dated event sequence | Full internal sequence, not assistant-truncated |
| `monthly` | Monthly rollups | Preserve empty months and null semantics |
| `event_totals` | Totals by event kind | Decimal strings |
| `safe_to_spend_context` | Exclusions, assumptions, warnings and coverage facts | Preserve missing vs zero |
| `read_only`, `persisted` | Mutation contract | Must be true and false respectively |

The exact field names must be reconciled against the live serializer before implementation. This table describes semantic requirements; do not rename existing API fields merely to match this document.

### Event facts

Each event should preserve the existing forecast fields: `date`, `kind`, `description`, `source`, `amount`, `cash_delta`, `projected_cash_after_event`, `projected_safe_to_spend_after_event`, `projected_spendable_after_buffer`, `funding_shortfall`, and `minimum_buffer_breached`.

Never infer missing event dates or source types. Unknown event kinds are not classified as income or outflow; surface them as unsupported coverage if they affect totals.

### Input validation

- Require the expected forecast schema/version or validate all required fields explicitly.
- Reject non-finite, malformed or missing monetary values where required.
- Parse monetary strings to `Decimal`; never use binary floating-point for money.
- Require event dates within the stated forecast interval and chronological ordering.
- Verify currency consistency for all aggregate calculations.
- Treat missing, null, zero, excluded, unavailable and not-applicable as distinct states.
- Require `read_only=true` and `persisted=false`; fail closed if this contract is violated.
- Do not accept model-supplied facts as analysis inputs.

## 4. Output contract

Return a versioned, JSON-serializable result. Proposed top-level shape:

```json
{
  "schema_version": "1.0",
  "as_of": "YYYY-MM-DD",
  "currency": "NGN",
  "horizon_days": 90,
  "summary": {
    "overall_status": "attention_required",
    "headline": "A projected funding shortfall is present in this forecast.",
    "risk_count": 1,
    "recommendation_count": 1
  },
  "coverage": {
    "status": "partial",
    "event_count_analyzed": 12,
    "known_limitations": [],
    "excluded_items": [],
    "overlap_warnings": []
  },
  "risks": [],
  "trends": [],
  "recommendations": [],
  "evidence": [],
  "calculation_policy": {
    "source": "IPILE_forecast_intelligence_engine",
    "money_arithmetic": "deterministic_decimal",
    "read_only": true,
    "persisted": false
  }
}
```

This is a contract sketch, not a promise that the illustrative values or statuses exist for a particular household.

### Risk object

Each risk must contain:

- `id`: stable deterministic identifier derived from rule code, event/source reference and date; not a random ID.
- `rule_code`: versioned rule identifier.
- `category`: one of the taxonomy values below.
- `severity`: `critical | high | medium | low | informational`.
- `status`: `triggered | watch | cleared | not_assessed`; omit `cleared` in one-off stateless analysis unless there is a real comparison baseline.
- `title`, `explanation`: concise human-readable text.
- `first_occurrence_date`, `last_occurrence_date`: ISO dates or null.
- `affected_amount`: amount string and currency, or null if not meaningful.
- `evidence_refs`: one or more IDs referencing evidence objects.
- `limitations`: explicit caveats.
- `confidence`: confidence level and reasons.

### Trend object

- `id`, `metric`, `direction`: `increasing | decreasing | stable | mixed | insufficient_data`.
- `periods_compared`, `values`, `change_amount`, `change_percent`: only when the underlying rollups support valid comparison.
- `interpretation`: factual statement, not causal speculation.
- `evidence_refs`, `confidence`, `limitations`.

### Recommendation object

- `id`, `rule_code`, `priority`, `title`, `action_to_consider`, `why_it_matters`.
- `triggering_risk_ids`, `evidence_refs`.
- `timing`: date or time window grounded in the event(s), otherwise null.
- `expected_effect`: qualitative only unless a deterministic scenario simulation has calculated a numeric effect.
- `requires_user_decision`: true.
- `execution_status`: always `not_executed` in Phase 4.1.4.

### Evidence object

- `id`, `source_engine`, `source_field`, `source_record_ref` (opaque internal reference; never expose database primary keys to the model/user unless already safe and intended).
- `observed_at` / `effective_date`, `value`, `currency`, `unit`.
- `evidence_type`: `observed | scheduled | projected | assumption | exclusion | warning`.
- `calculation`: rule/calculation identifier and version.
- `scope`: horizon, household base currency and included source classes.
- `limitations`.

Evidence values must be copied from source outputs or derived by deterministic rules. Avoid including member-level private details or raw provider payloads.

## 5. Risk taxonomy and deterministic rules

All rules are versioned. Thresholds that are not already inherent in the deterministic forecast must be explicit policy configuration, not hidden constants or LLM judgement. Initial threshold defaults require product approval and should be configurable per household where appropriate.

| Category | Rule code (proposed) | Trigger | Severity policy |
|---|---|---|---|
| Funding shortfall | `FUNDING_SHORTFALL_V1` | Any dated event has `funding_shortfall=true`, or forecast minimum Safe-to-Spend is below zero | Critical if the engine marks shortfall; do not independently recompute it |
| Minimum buffer | `MINIMUM_BUFFER_BREACH_V1` | Any event has `minimum_buffer_breached=true`, or minimum after-buffer amount is below zero | High; critical only if a funding shortfall also exists |
| Obligation concentration | `OBLIGATION_CONCENTRATION_V1` | Multiple obligations fall within a configured rolling window, with a configured material total or share of opening liquid cash | Medium/high based on approved thresholds; if no threshold configured, report descriptive concentration only |
| Near-term outflow pressure | `NEAR_TERM_OUTFLOW_PRESSURE_V1` | Dated outflows within configured near-term window are material relative to available projected Safe-to-Spend | Medium/high only with approved denominator and thresholds |
| Income timing dependency | `INCOME_TIMING_DEPENDENCY_V1` | A projected shortfall is avoided only after a later scheduled income/contribution event | Medium/high; clearly label expected inflows as scheduled/expected, not guaranteed |
| Cash-flow deterioration | `CASH_FLOW_DETERIORATION_V1` | Comparable monthly net cash flow declines across sufficient complete monthly buckets | Medium; no causal explanation |
| Projection coverage | `FORECAST_COVERAGE_LIMITATION_V1` | Exclusions, unsupported currencies, potential overlap, missing schedules or bounded event output affect interpretation | Informational; lower confidence, not a financial risk by itself |
| Cash/Safe-to-Spend divergence | `CASH_STS_DIVERGENCE_V1` | Cash remains positive while Safe-to-Spend or after-buffer spendable amount breaches a threshold | High/medium; explain that liquid cash is not wholly discretionary |

Rules must use the engine's already-calculated flags and totals wherever possible. Avoid duplicating Safe-to-Spend formula logic in the intelligence layer.

### Severity precedence

1. A deterministic funding-shortfall flag is the highest urgency.
2. A minimum-buffer breach is a high-priority warning even when projected cash remains positive.
3. Concentration and timing dependency are secondary pressure indicators.
4. Coverage limitations reduce confidence and may suppress recommendations; they do not increase monetary risk severity.
5. Do not combine multiple risks into a single amount unless the source engine has already established that they are non-overlapping.

### No double counting

- A recurring expense and an obligation may represent the same payment. Preserve the forecast overlap warning and do not sum them as distinct liabilities for a new risk amount.
- Contribution agreements and recurring income may represent the same receipt. Do not count both as independent income for dependency metrics without verified identity/linkage.
- Do not sum risk affected amounts across overlapping windows or categories.
- Use unique source references where available. If source identity cannot be reconciled, label the overlap as unresolved.

## 6. Trend calculations

Trends are calculated only from complete, comparable monthly rollups in the same household base currency.

### Candidate metrics

- Net dated cash flow.
- Scheduled income.
- Expected contributions (kept separate from scheduled earned income).
- Scheduled expenses.
- Giving.
- Obligations.
- Closing projected cash.
- Closing projected Safe-to-Spend.
- Lowest projected Safe-to-Spend.

### Comparison rules

1. Compare only buckets with equivalent definitions and known boundaries.
2. A partial current month must not be compared as if it were a complete month. Use complete prior months, or explicitly label partial-period comparisons and normalize only if a deterministic source supports that normalization.
3. A 7-day horizon does not provide sufficient monthly history for a trend. Return `insufficient_data`.
4. With two comparable points, describe a change, not a persistent trend. Persistent direction requires at least three comparable periods.
5. Percentage change is null when the prior value is zero or the sign change makes the percentage misleading. Prefer absolute change and explain sign changes.
6. Do not infer seasonality from a small number of periods.
7. Do not claim spending caused deterioration unless transaction/category evidence supports that causal link.
8. Keep expected contributions separate from verified receipts and from recurring income.
9. Trends describe forecast composition, not historical behaviour, unless a separate historical source is explicitly added and labelled.

For monthly metric values (x_1, x_2, ldots, x_n), the deterministic layer may calculate absolute change between comparable endpoints. A direction label is allowed only under a documented tolerance policy. The tolerance must be configurable and tested; do not use arbitrary floating point comparisons.

## 7. Recommendation policy

Recommendations are deterministic templates selected from verified risks and evidence. The language model may tailor wording but may not create a new financial action unsupported by the rules.

| Trigger | Permitted recommendation to consider | Prohibited inference |
|---|---|---|
| Funding shortfall | Review discretionary outflows and confirm timing/amount of expected receipts before the shortfall date | Assume income will arrive or instruct the household to borrow |
| Buffer breach | Review upcoming commitments and consider protecting the configured minimum buffer | Treat the buffer as money available to spend |
| Obligation concentration | Review whether commitments can be planned/funded earlier; confirm due dates | Suggest missing/late payment is certain |
| Income timing dependency | Confirm expected receipt date and maintain a contingency plan | Treat contribution or salary as guaranteed |
| Cash-flow deterioration | Review the largest verified contributing categories if category evidence exists | Claim overspending or blame a household member |
| Coverage limitation | Complete missing dates, currencies or duplicate-record review | Make a confident recommendation from incomplete data |
| Cash/Safe-to-Spend divergence | Explain the difference and review protected cash/commitments | Recommend spending liquid cash simply because it is positive |

Rules:

- Every recommendation must reference at least one triggered risk and one evidence item.
- Recommendation text must be framed as an option for the household, not an instruction.
- Never promise a numeric outcome. Numeric impact is permitted only when returned by the deterministic scenario simulator with matching assumptions.
- Never recommend credit, investment liquidation, asset sales, transfers, or payment actions in this phase.
- Never infer intent, household conflict, health, employment status or personal characteristics.
- If coverage is insufficient or evidence conflicts, suppress the recommendation or make the data-quality task the only recommendation.
- Every recommendation includes `requires_user_decision=true` and `execution_status=not_executed`.

## 8. Confidence and coverage model

Confidence describes the strength of evidence for a specific insight; it is not a probability that a future event will happen.

| Level | Definition | Permitted use |
|---|---|---|
| High | Direct deterministic engine flag/value; complete relevant event coverage; no material unresolved overlap or currency exclusion | State the forecast result clearly while still describing it as projected |
| Medium | Deterministic evidence exists but a relevant assumption, limited horizon, partial coverage or unresolved overlap affects interpretation | Qualify the finding and disclose the limitation |
| Low | Indirect inference, sparse data, conflicting evidence or material missing fields | Do not produce high-impact recommendation; show a data limitation or suppress |
| Not assessed | Required inputs unavailable or invalid | No risk conclusion |

Coverage must be independent of confidence. Return a coverage status (`complete | partial | insufficient`) and explicit arrays for known limitations, exclusions and overlap warnings. Do not create a single percentage score until there is a defensible denominator for what constitutes complete household coverage.

Confidence reasons should be machine-readable codes, e.g. `ENGINE_FLAG_DIRECT`, `EVENT_COVERAGE_COMPLETE`, `CURRENCY_EXCLUDED`, `POTENTIAL_DUPLICATE_SOURCE`, `PARTIAL_PERIOD`, `INSUFFICIENT_MONTHS`, `INPUT_MISSING`.

Never equate high confidence in arithmetic with certainty that scheduled events will occur.

## 9. Assistant integration contract

Add a fixed allowlisted, owner/partner-only read-only tool (proposed name: `get_forecast_intelligence`) with strict arguments:

```json
{
  "horizon_days": 90,
  "include_trends": true,
  "include_recommendations": true
}
```

- `horizon_days` must be one of 7, 30, 60, 90, 180, 365.
- Boolean fields default to true and reject unknown arguments.
- No household ID, member ID, account ID, SQL, URL, free-form rule or arbitrary threshold argument.
- Tool calls the full internal forecast and intelligence service, then applies provider-context size limits.
- If insight/evidence payload must be truncated, preserve risk summary, highest-severity risks, their evidence, coverage limitations and explicit truncation metadata. Never truncate evidence while retaining a recommendation that depends on it.
- Route high-confidence forecast risk/trend questions to this tool before model completion.
- If the tool fails, use a safe fallback that says the forecast intelligence could not be assessed; do not invent a risk-free status.
- Extend assistant response validation to reject financial amounts not present in tool evidence, while ensuring the evidence payload is available to the validator.
- The model must distinguish actual cash, projected cash, Safe-to-Spend and buffer-adjusted spendable amount.
- Do not allow model history to override current tool results.

## 10. Presentation contract

The web experience should present, in order:

1. Forecast status summary and as-of date/horizon.
2. Highest-severity risks with date, amount/currency, explanation and source evidence.
3. Trends with periods compared and limitations.
4. Recommendations with the evidence that triggered each.
5. Coverage, exclusions, overlap warnings and assumptions.

Every card should visually distinguish:
- Actual/observed facts.
- Scheduled commitments.
- Expected receipts.
- Projected values.
- Assumptions and exclusions.

Do not use a generic "AI score" as a substitute for evidence. Provide empty states such as "No funding shortfall is indicated by the dated events in this forecast" only when the engine was successfully evaluated and coverage limitations are disclosed. Never translate missing data into "no risk".

## 11. Phase 4.1.4 test plan and acceptance gates

### Unit tests

- Valid complete forecast produces stable schema/version and deterministic IDs.
- Repeated analysis of identical input returns identical output.
- Every monetary value remains Decimal-safe and currency-scoped.
- Malformed, non-finite, missing and inconsistent input fails closed.
- Unknown event kinds do not silently alter inflow/outflow metrics.
- Funding-shortfall rule fires only from engine flags/validated minimums.
- Minimum-buffer rule distinguishes positive cash from insufficient Safe-to-Spend.
- Same-day outflow/inflow order is inherited from the forecast, not recomputed.
- No duplicate counting across recurring/obligation and contribution/recurring-income overlaps.
- Trend requires sufficient comparable monthly periods; partial months and zero baselines handled correctly.
- Confidence and coverage downgrade when exclusions, overlaps or missing evidence are material.
- Recommendation requires risk/evidence references and is suppressed for low-confidence unsupported inference.
- No recommendation proposes execution, borrowing, liquidation or investment actions.

### Service/integration tests

- Owner/partner can call the new tool; member/viewer/advisor cannot access owner/partner-only forecast intelligence.
- Caller cannot override household context or pass arbitrary thresholds.
- Tool uses full timeline internally even if provider payload is bounded.
- Provider payload is sanitized and size-bounded without orphaning evidence references.
- API and assistant outputs are read-only and persisted=false.
- Before/after snapshots show no changes to transactions, accounts, recurring templates, obligations, occurrences, contributions or allocations.
- Existing forecast and Safe-to-Spend outputs remain unchanged.
- Assistant answers cite only returned insight/evidence facts; unsupported amounts and absence claims are rejected.
- Tool failure does not become a false "all clear".

### Frontend tests

- Risks, trends, recommendations and evidence render from API data, not hardcoded assumptions.
- Severity, projection status, dates and currency are clear and accessible.
- Partial/insufficient coverage is visible.
- No-risk, no-trend and unavailable states are distinct.
- Truncation is disclosed.
- No action control implies a payment, transfer or mutation exists.

### Release acceptance

- Phase 4.1.3 acceptance is separately green and recorded.
- Phase 4.1.4 targeted backend tests and full regression suite pass.
- Frontend typecheck, tests and production build pass.
- Authenticated staging tests cover all supported horizons and role boundaries.
- Forecast and intelligence are deterministic across repeated calls.
- Database no-mutation evidence is recorded.
- Staging deployment is verified on the reviewed commit.
- Production remains unchanged until separately authorised.

## 12. Delivery plan (one step at a time)

1. **Specification review (this document):** agree on semantics, thresholds and recommendation policy. No code change to runtime.
2. **Contract reconciliation:** compare this semantic contract against the exact live forecast serializer, API schema, privacy sanitizer and provider token limits. Record field mapping and any gaps.
3. **Pure analysis engine:** implement validation, evidence, risk rules, confidence and coverage with no DB writes.
4. **Trend engine:** add comparable-period analysis with partial-month safeguards.
5. **Recommendation rules:** deterministic templates with risk/evidence references.
6. **Assistant tool:** allowlisted, owner/partner-only, strict schema and safe fallback.
7. **Frontend presentation:** insight cards and evidence/coverage details.
8. **Acceptance and staging:** run tests, prove read-only behaviour, verify staging. Do not release until Phase 4.1.3 gate is closed.

## 13. Phase 4.2 boundary

Phase 4.2 is a separate lifecycle capability. It may reuse the 4.1.4 rules, but adds:

- Scheduled or event-triggered reevaluation.
- Persisted insight lifecycle and deduplication.
- User-configurable alert preferences, quiet hours and delivery channels.
- Notification queues, retries, delivery receipts and failure handling.
- Acknowledgement, snooze, resolve and reopen states.
- Monitoring windows and escalation policy.

Do not implement any of those lifecycle or delivery features in 4.1.4. The 4.1.4 engine should remain callable on demand and side-effect free so Phase 4.2 can safely orchestrate it later.

## 14. Open product decisions required before coding

The engine can be implemented with deterministic forecast flags and descriptive findings immediately. The following choices require explicit product approval before numeric thresholds are enabled:

1. What constitutes "near-term" for obligation concentration: 7, 14 or 30 days?
2. What minimum materiality threshold should qualify an obligation cluster (fixed amount, percentage of liquid cash, or both)?
3. What percentage/tolerance constitutes a meaningful monthly trend?
4. Should household owners be able to configure these thresholds, or should they be centrally versioned policy defaults initially?
5. Should insight cards appear only on the forecast screen, or also on the household dashboard?

Until approved, do not silently choose financial thresholds. Implement the deterministic engine flags first and report concentration descriptively without classifying materiality.
