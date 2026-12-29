# Phase 4.1.4 — Forecast Intelligence Contract Reconciliation

**Status:** Step 3 complete — repository contract audited and reconciled  
**Base:** `main`, after PR #174 merge  
**Scope:** Documentation and implementation contract only. No runtime code, schema, migration, or deployment changes.

## 1. Executive result

The Phase 4.1.4 specification is directionally sound, but its proposed interface is not a literal match for the existing forecast implementation. The intelligence engine must be built against the deterministic forecast service's actual semantics and must not assume that the API response, assistant payload, and internal event stream are identical.

The most consequential findings are:

1. The forecast service accepts only the six supported horizons (7, 30, 60, 90, 180, 365), while the HTTP query validator currently accepts any integer from 1 through 365 before the service rejects unsupported values.
2. The forecast service constructs all dated events and daily projections internally, but its returned `timeline` is capped at 500 entries. The assistant tool then applies a second cap of 12.
3. The privacy sanitizer removes generic `description` fields and keys ending in `_description`, `_note`, or `_memo`. The assistant's sanitized forecast therefore does not preserve the API's timeline `description` value.
4. The forecast payload contains projected monthly rollups, not historical actual monthly observations. Those rollups alone cannot support historical trend claims.
5. The engine distinguishes projected cash, raw projected Safe-to-Spend, and Safe-to-Spend after the minimum buffer. These are not interchangeable.
6. The forecast explicitly excludes several classes of information from dated timeline events and can exclude foreign-currency contribution amounts.

**Implementation consequence:** create a pure analysis service that consumes a private, complete, typed forecast-analysis input produced by the deterministic forecast service before the API's 500-event cap and assistant's 12-event cap. Preserve the existing API and assistant contracts unless separately versioned and reviewed.

## 2. Authoritative source files inspected

| Concern | Repository source | Contract evidence |
|---|---|---|
| Forecast construction and event ordering | `backend/app/services/cash_flow_forecast.py` | Internal event kinds, daily projection, monthly rollups, coverage, warnings and read-only markers |
| HTTP endpoint | `backend/app/api/v1/cash_flow.py` | `GET /api/v1/cash-flow/forecast`, owner/partner dependency, query validation |
| HTTP response schema | `backend/app/schemas/cash_flow_forecast.py` | Pydantic response fields and typed date/money values |
| Money serialization | `backend/app/schemas/money.py` | `MoneySigned` serializes signed Decimal values to two-decimal strings |
| Assistant tool and argument schema | `backend/app/services/assistant_tools.py` | `get_cash_flow_forecast`, strict five-value horizon enum, owner/partner gating, 12-event provider slice |
| Privacy boundary | `backend/app/services/privacy_gateway.py` | Recursive key filtering and PII redaction |
| Provider runtime | `backend/app/services/assistant_runtime.py` | 12,000-byte tool-result ceiling and rejection behavior |
| Frontend API contract | `frontend/lib/api.ts` | `CashFlowForecastEvent`, `CashFlowForecastMonth`, `CashFlowForecast` TypeScript types and API client |
| Forecast feature explanation | `docs/PHASE_4_1_3_FINANCIAL_TIMELINE.md` | User-facing semantics and coverage notes |
| 4.1.4 semantic design | `docs/PHASE_4_1_4_FORECAST_INTELLIGENCE_SPEC.md` | Intended risk, trend, evidence, confidence and recommendation behavior |

## 3. Forecast input contract — actual fields

### 3.1 Top-level forecast object

The deterministic service returns these fields:

| Actual field | Type / meaning | Intelligence use |
|---|---|---|
| `source` | Constant source identifier: `IPILE_cash_flow_forecast_engine` | Validate source engine |
| `currency` | Household base currency | Mandatory currency scope for every monetary fact |
| `cash_basis` | Text describing included shared active bank/cash/wallet balances and protected-balance treatment | Explain projection scope; do not parse as numeric evidence |
| `as_of` | ISO date | Forecast reference date |
| `horizon_days` | Integer from supported set | Requested horizon |
| `horizon_end` | ISO date | Inclusive end date: `as_of + horizon_days` |
| `opening_cash` | Signed formatted money string | Starting projected cash |
| `opening_safe_to_spend` | Signed formatted money string | Starting raw Safe-to-Spend |
| `projected_closing_cash` | Signed formatted money string | Closing cash projection |
| `projected_closing_safe_to_spend` | Signed formatted money string | Closing raw Safe-to-Spend projection |
| `projected_closing_after_minimum_buffer` | Signed formatted money string | Closing raw Safe-to-Spend less configured minimum buffer |
| `lowest_projected_cash` | Signed formatted money string | Lowest cash point, including opening cash |
| `lowest_projected_safe_to_spend` | Signed formatted money string | Lowest raw Safe-to-Spend point, including opening value |
| `lowest_projected_after_minimum_buffer` | Signed formatted money string | Lowest raw Safe-to-Spend less minimum buffer |
| `funding_shortfall` | Boolean | True when lowest raw projected Safe-to-Spend is below zero |
| `minimum_buffer_breached` | Boolean | True when lowest raw projected Safe-to-Spend is below configured minimum buffer |
| `event_count` | Integer | Number of generated dated events before timeline truncation |
| `event_totals` | Map of event kind to formatted money | Aggregate scheduled amounts by kind |
| `monthly` | Ordered monthly rollup list | Projected month-level cash-flow analysis |
| `timeline` | Daily event rows, currently capped to first 500 | API display data only; not sufficient as the canonical analysis input when truncated |
| `timeline_truncated` | Boolean | Indicates more than 500 daily event rows were generated |
| `safe_to_spend_context` | Named current-period deductions and buffer facts | Coverage/explanation evidence; do not add these again to forecast totals |
| `contributions` | Contribution summary including expected, verified received, outstanding and other-currency outstanding | Explain dated contribution scope and exclusions |
| `coverage` | Explicit booleans and a coverage note | Primary coverage evidence |
| `warnings` | List of duplicate-modelling and projection caveats | Preserve as warnings/limitations |
| `read_only` | Must be true | Contract invariant |
| `persisted` | Must be false | Contract invariant |

Money is represented as signed decimal strings with two decimal places at the Pydantic boundary. The intelligence service must parse money into `Decimal`, reject non-finite values and keep the household currency attached to each amount. It must not use binary floating-point arithmetic for financial comparisons.

### 3.2 Actual timeline event shape

The public event object uses these exact names:

| Field | Meaning |
|---|---|
| `date` | ISO date |
| `kind` | One of `obligation`, `scheduled_expense`, `scheduled_giving`, `scheduled_income`, `expected_contribution` |
| `description` | Event label; maximum 120 characters in the builder |
| `source` | Source class: `recurring_transaction`, `obligation_occurrence`, `obligation_schedule`, or `contribution_agreement` |
| `amount` | Positive event amount in household base currency |
| `cash_delta` | Signed cash movement; inflow positive, outflow negative |
| `projected_cash_after_event` | Cash after this event |
| `projected_safe_to_spend_after_event` | Raw Safe-to-Spend after this event |
| `projected_spendable_after_buffer` | Raw Safe-to-Spend less minimum buffer |
| `funding_shortfall` | Whether raw Safe-to-Spend is negative after the event |
| `minimum_buffer_breached` | Whether raw Safe-to-Spend is below minimum buffer after the event |

The private builder event uses `label` before serialization. The API schema exposes `description`. The assistant sanitizer removes `description`; therefore the new assistant-facing insight payload must not depend on that key surviving sanitization. Use a safe, allowlisted field such as `event_label` in the new insight output and keep it sourced from the validated private event label. Do not change the existing forecast API field name solely for the intelligence feature.

### 3.3 Actual monthly rollup shape

The monthly rows expose:

- `month`
- `income`
- `contributions`
- `expenses`
- `giving`
- `obligations`
- `inflows`
- `outflows`
- `net`
- `opening_cash`
- `closing_cash`
- `opening_safe_to_spend`
- `closing_safe_to_spend`
- `closing_after_minimum_buffer`
- `lowest_projected_safe_to_spend`
- `event_count`

All monetary fields are serialized strings. A month with no dated events is still returned as a flat projection with zero movements and carried-forward balances. That is an explicit zero-movement projection, not evidence of missing data.

**Trend limitation:** these are forecast months, not actual historical months. They can support clearly labelled projected month-to-month comparisons, but cannot support claims such as historical income deterioration, historical spending growth or a household's past trend. Historical trend analysis requires a separate deterministic actuals source and comparable completed periods.

## 4. Forecast generation semantics that must be preserved

1. The service computes `end = as_of + horizon_days`; events dated on both the as-of date and horizon-end date can be included. Do not assume the date span contains exactly `horizon_days` calendar dates.
2. The opening cash comes from eligible shared active bank, cash and wallet accounts included by Safe-to-Spend rules.
3. Opening Safe-to-Spend is the deterministic current Safe-to-Spend value.
4. Current Safe-to-Spend already deducts due-today and overdue obligations. The forward obligation event stream begins from the next day to avoid deducting those obligations twice.
5. Recurring transaction events are limited to active, non-deleted recurring records associated with eligible shared active accounts and supported types: income, expense and giving.
6. Stale recurring schedules may be advanced to the next occurrence in memory; the forecast does not update the stored recurring template.
7. Obligation occurrences use the remaining unfunded amount (`amount - funded_amount`, floored at zero). Materialized occurrences are authoritative; future schedule rows are generated after the last represented occurrence.
8. Dated contribution agreements are included only when outstanding is positive, the due date is a date, and the agreement currency matches the household base currency. Other-currency outstanding is reported separately and excluded from the event timeline.
9. Same-day outflows (`obligation`, `scheduled_expense`, `scheduled_giving`) are ordered before same-day inflows (`scheduled_income`, `expected_contribution`). The intelligence layer must preserve this ordering and must not re-sort or recalculate event balances.
10. Each dated event applies the same signed delta to projected cash and raw Safe-to-Spend. The minimum buffer is subtracted as a separate derived view; the raw Safe-to-Spend series is not itself buffer-adjusted.
11. The `funding_shortfall` flag means raw Safe-to-Spend below zero. The `minimum_buffer_breached` flag means raw Safe-to-Spend below the configured minimum buffer. These are distinct conditions.
12. Forecast output is `read_only: true` and `persisted: false`; the intelligence service must retain this invariant.

## 5. Coverage, exclusions and duplicate-modelling cautions

The service currently reports these coverage keys:

- `recurring_transactions: true`
- `obligation_occurrences_and_schedules: true`
- `dated_contribution_agreements: true`
- `recorded_one_off_future_income: false`
- `undated_expected_income_remaining_current_period_in_timeline: false`
- `minimum_buffer_applied_to_raw_safe_to_spend: false`
- `minimum_buffer_adjusted_series: true`
- `coverage_note`

The `safe_to_spend_context` includes:

- `minimum_buffer`
- `protected_cash_held`
- `protected_savings`
- `pending_transactions`
- `committed_obligations_due_or_overdue`
- `undated_expected_income_remaining_current_period`
- `undated_mandatory_allocations_current_period`
- `undated_sinking_fund_requirements_current_period`

The contribution summary includes:

- `expected_contributions`
- `verified_received`
- `outstanding`
- `other_currency_outstanding`

Warnings explicitly identify possible duplicate representation between:
- a recurring bill and a separately configured obligation; and
- a contribution agreement and a recurring income template.

Do not sum these potentially overlapping sources as independent economic events without a verified deduplication rule. The forecast currently warns the user but does not establish that two similar events are duplicates. The intelligence engine should preserve the warning and lower confidence where the overlap materially affects a conclusion; it must not silently remove one event.

Coverage must not be expressed as a percentage because the engine does not provide a defensible denominator for all household obligations/income. Do not infer that absent or excluded records are zero.

## 6. API contract and horizon mismatch

The endpoint is `GET /api/v1/cash-flow/forecast`, owner/partner only, using the authenticated household context. The caller cannot supply a household identifier.

Current endpoint query validation is `ge=1, le=365`, but the service supports only `{7, 30, 60, 90, 180, 365}`. As a result, values such as 14 pass the query validator and then fail in the service as a 400 response.

**Reconciled contract:** the intelligence tool and future API contract should accept only the five supported horizon values. A follow-up API hardening change should make the HTTP query schema reflect the same enum; that change is not part of this documentation-only reconciliation commit.

The Pydantic response model is `CashFlowForecastOut`. Its money fields use `MoneySigned`, which parses signed decimal values and serializes to two-decimal strings. The frontend mirrors this shape in `CashFlowForecast`, `CashFlowForecastEvent` and `CashFlowForecastMonth` in `frontend/lib/api.ts`.

## 7. Assistant tool, privacy and provider limits

### 7.1 Existing assistant tool

The current assistant tool is `get_cash_flow_forecast`, not the proposed `get_forecast_intelligence`.

- Only owner and partner roles may access it.
- Arguments are strict and forbid unknown keys.
- The only accepted argument is `horizon_days`, with enum `7 | 30 | 90 | 180 | 365`, default 90.
- It calls `build_cash_flow_forecast`.
- It truncates `timeline` to 12 rows and sets `timeline_truncated` based on `event_count > 12`.
- It then passes the result through `sanitize_provider_context`.

The 4.1.4 intelligence tool should be added as a distinct allowlisted tool, owner/partner gated, with strict arguments. It should call the deterministic forecast builder and the pure analysis engine, not call the existing 12-event assistant result as its input.

### 7.2 Privacy sanitizer behavior

The sanitizer recursively:
- removes exact sensitive keys and exact `id`;
- removes keys ending in `_id`, `_secret`, `_key`, `_token`, `_credential`, `_description`, `_memo`, `_narration`, `_note`, or `_notes`;
- redacts emails, UUIDs, phone numbers, long digit sequences and bearer tokens inside string values;
- converts unknown non-primitive objects to `None`.

Important consequences for the new output schema:

- Do not use a generic `description` field for information that must reach the model. Prefer explicitly allowlisted, non-sensitive keys such as `summary_text`, `explanation_text`, `event_label` and `evidence_label`.
- Do not put UUIDs, database primary keys, member/account identifiers or personal information in evidence references.
- Evidence references should be deterministic opaque tokens generated from safe, non-identifying forecast coordinates (for example, event date + event kind + stable ordinal within that forecast), not raw database identifiers.
- Validate the sanitized payload in tests; do not assume a successful sanitizer call preserves every key.

### 7.3 Provider payload ceiling

The assistant runtime defines `MAX_TOOL_RESULT_BYTES = 12_000`. It serializes sanitized tool results to compact UTF-8 JSON and rejects a result exceeding this byte ceiling with a generic oversized-result error. It does not currently implement semantic truncation or preserve critical evidence automatically.

The 4.1.4 output must therefore be intentionally compact before it reaches the runtime. The analysis engine should calculate all risks/trends/recommendations from the complete private forecast input, then construct a bounded provider payload with:
- summary facts;
- highest-priority risks;
- only evidence referenced by retained risks/recommendations;
- concise coverage limitations and exclusions;
- explicit `payload_truncated` / omitted-item counts where applicable.

Never keep a recommendation if its supporting risk or evidence was removed. If the minimum safe payload cannot fit under the existing limit, fail closed with an explicit unavailable result rather than passing a partial or misleading insight set. The 12,000-byte check is a hard byte ceiling, not a token count.

## 8. Reconciled 4.1.4 internal contracts

### 8.1 Internal input

Do not feed the analysis engine the API response or assistant-truncated payload as its canonical input.

Introduce a private, typed analysis input built by the deterministic forecast service, containing:
- validated forecast metadata and top-level money facts;
- the complete generated daily event sequence (not the 500-row API slice and not the 12-row assistant slice);
- complete monthly projected rollups;
- safe-to-spend context;
- contribution summary;
- coverage flags and warnings;
- source/version metadata.

The public builder can retain its existing output for backwards compatibility. The preferred implementation is a refactor that shares one internal calculation result between the existing public serializer and the private analysis-input builder, ensuring the two views cannot diverge. Do not duplicate forecast arithmetic in the intelligence module.

### 8.2 Analysis output

Use a versioned internal output contract, for example `forecast_intelligence.v1`, with these sections:

- `schema_version`
- `source_engine`
- `as_of`, `currency`, `horizon_days`, `horizon_end`
- `summary` — bounded plain-language facts and engine flags
- `coverage` — status, limitations, exclusions and overlap warnings
- `risks` — stable rule code, severity, dates, currency-scoped amounts, evidence references and confidence
- `trends` — only supported projected comparisons unless actual-history data is added
- `recommendations` — optional, rule-based and linked to risk/evidence references
- `evidence` — safe field names, source engine/field, value, unit/currency, observed/effective date and limitation
- `read_only: true`
- `persisted: false`
- `payload_truncated` and omitted counts for bounded provider output

Do not rename or alter the existing forecast API response to fit this contract. Keep the internal analysis result separate from the provider projection and frontend view model.

### 8.3 Evidence and identifiers

Evidence should identify the forecast field and the safe event coordinate that supports a claim. It must not contain account, household, member or record IDs. Use deterministic references scoped to one forecast invocation. A reference is not a database identity and must not be reusable across households.

Money evidence must always include:
- amount as a decimal string;
- currency;
- semantic measure (cash, raw Safe-to-Spend, after-buffer spendable amount, scheduled inflow/outflow);
- projection/observation status;
- as-of or event date;
- source engine and source field.

### 8.4 Risk rules supported directly by current forecast data

The following can be implemented without inventing new financial thresholds:

| Rule | Existing evidence | Implementation constraint |
|---|---|---|
| Funding shortfall | Top-level `funding_shortfall`, `lowest_projected_safe_to_spend`; event flag and post-event Safe-to-Spend | Use engine flag and exact lowest value; do not recompute event balances |
| Minimum-buffer breach | Top-level `minimum_buffer_breached`, `lowest_projected_after_minimum_buffer`; event flag | Keep distinct from funding shortfall |
| Dated outflow pressure | Ordered dated event sequence and post-event balances | Describe dates and sequence; no materiality threshold until approved |
| Obligation concentration | `obligation` events grouped by date/window | Descriptive grouping only until near-term window/materiality are approved |
| Income timing dependency | Scheduled inflows and preceding outflows in event order | Describe reliance on expected/scheduled receipts; do not imply certainty |
| Coverage limitation | Coverage booleans, coverage note, contribution exclusions, warnings | Explicitly state not assessed/excluded areas |
| Potential duplicate modelling | Forecast warnings and same-date/similar source events | Flag as possible overlap, never auto-deduplicate |
| Cash vs Safe-to-Spend divergence | Opening/projected cash, raw Safe-to-Spend, protected balances, buffer | Explain measures separately; do not infer positive cash is spendable |

The proposed `CASH_FLOW_DETERIORATION_V1` rule is **not supportable as a historical deterioration rule from this forecast object alone**. It may be implemented only as a clearly labelled projected trajectory comparison or deferred until a historical actuals contract exists.

The proposed `CASH_STS_DIVERGENCE_V1` can be supported descriptively by comparing same-date cash and Safe-to-Spend values, but must not claim a specific cause beyond the supplied cash-basis and Safe-to-Spend context.

## 9. Trend contract correction

The existing `monthly` array contains forecast projections for months intersecting the horizon, including the current partial month and flat months with no events. It does not contain historical actuals.

Therefore:
- Do not use these monthly rows to claim historical trend, seasonality or past deterioration.
- A projected month-over-month comparison may be shown only with explicit projected labels and comparable period boundaries.
- The current month is generally partial and must be marked as partial; do not compare it as though it were a completed month.
- A 7-day horizon does not provide enough monthly observations for trend analysis.
- If product requires actual trends, add a separate deterministic historical period-activity input with actual period start/end and completeness metadata. Do not infer it from forecast rollups.

## 10. Reconciled assistant and frontend integration

### Assistant

- Add `get_forecast_intelligence` as a new owner/partner-only tool; preserve `get_cash_flow_forecast`.
- Strict arguments: supported `horizon_days`, `include_trends`, `include_recommendations`; reject unknown keys.
- Use the full private analysis input before applying provider output bounds.
- Apply privacy sanitization to the new allowlisted output and test exact post-sanitization shape.
- Enforce the existing 12,000-byte runtime limit; design payload budgets below the hard limit to leave room for tool wrapper overhead.
- Add forecast-intelligence intent routing and deterministic fallback for engine failure/unavailable assessment.
- Ensure any numeric statement can be traced to a returned evidence item; current runtime prompt says amounts must appear in tool results, but the new insight tool should also expose a structured evidence list to the answer validator.
- Do not turn a rejected/oversized tool result into an all-clear.

### Frontend

The existing TypeScript forecast contracts are in `frontend/lib/api.ts`. No dedicated forecast-intelligence response type was identified in the inspected API type definitions.

Add a separate typed intelligence view model and render it from returned API/tool data. Do not overload `CashFlowForecast` or hardcode risk thresholds in React. Display:
- as-of date, currency and horizon;
- projected status and highest-severity risks;
- dates and evidence references;
- projected comparisons clearly distinguished from historical actuals;
- coverage exclusions and overlap warnings;
- separate unavailable, no-triggered-risk and insufficient-coverage states.

A recommendation card is informational only; no payment, transfer, investment or record mutation control is in scope.

## 11. Required tests derived from actual implementation

### Forecast adapter / contract tests

- Assert exact actual field names and all supported event kinds.
- Reject unsupported source identifier, currency mismatch, invalid date ordering, malformed money and non-finite values.
- Verify all signed money fields parse as Decimal and retain currency.
- Verify API output remains unchanged by the new private analysis adapter.
- Verify analysis receives more than 12 events when the full forecast contains them.
- Verify analysis receives events beyond the API's 500-row display cap when generated count exceeds 500.
- Verify `timeline_truncated` is preserved as a coverage limitation in API/provider projections.
- Verify same-day event order is inherited exactly from the deterministic service.
- Verify due-today/overdue obligations are not double-counted as forward events.
- Verify foreign-currency contribution exclusions and duplicate-modelling warnings reduce coverage/confidence appropriately.

### Sanitizer and provider-size tests

- Verify `description` and `*_description` are removed by the existing sanitizer.
- Verify safe alternate keys such as `event_label`, `summary_text`, `explanation_text` and `evidence_ref` survive.
- Verify UUIDs, emails, phone numbers, long digit strings and database IDs do not appear in provider output.
- Verify retained risks/recommendations never reference omitted evidence.
- Verify compact UTF-8 serialized result remains below 12,000 bytes.
- Verify oversized payload fails closed and never becomes a no-risk answer.

### Trend and risk tests

- Verify no historical trend is emitted from projected monthly rows.
- Verify projected comparisons are labelled projected and partial months are handled explicitly.
- Verify funding shortfall and minimum-buffer breach remain separate.
- Verify descriptive obligation concentration does not apply unapproved thresholds.
- Verify possible duplicate events are disclosed and not silently removed.
- Verify no finding interprets excluded or missing data as zero.

### Read-only and role tests

- Preserve owner/partner authorization and authenticated household context.
- Reject arbitrary household/member/account identifiers and unknown arguments.
- Capture before/after snapshots for financial tables and schedules around repeated intelligence calls.
- Assert `read_only=true`, `persisted=false`.
- Assert repeated analysis of identical input is deterministic.

## 12. Decisions still requiring product approval

The contract audit does not resolve these policy decisions:

1. Near-term obligation window: 7, 14 or 30 days.
2. Materiality threshold for obligation clusters: fixed amount, percentage of liquid cash, or both.
3. Meaningful projected month-over-month change threshold.
4. Household-configurable thresholds versus centrally versioned defaults.
5. Initial placement: forecast screen only or household dashboard as well.

Until approved, the implementation may surface engine flags and descriptive dated-event clusters, but must not silently classify materiality or trend significance using arbitrary thresholds.

## 13. Implementation sequence after this reconciliation

1. Refactor the forecast builder to expose a private complete analysis input without changing public API behavior.
2. Implement strict input validation and stable evidence references.
3. Implement engine-flag-based funding and buffer risks.
4. Implement coverage and overlap findings.
5. Implement descriptive obligation concentration and income timing findings without unapproved thresholds.
6. Implement projected-only comparison logic, or defer trends until actual historical data is available.
7. Implement optional deterministic recommendations linked to risk/evidence.
8. Add the assistant tool, safe provider projection and response grounding.
9. Add frontend types and evidence-first presentation.
10. Complete targeted and regression acceptance. Keep production unchanged until separately authorised and the Phase 4.1.3 acceptance gate is evidenced as green.

## 14. Explicit non-scope

This reconciliation does not implement:
- scheduled proactive monitoring or notifications;
- persisted insight lifecycle, acknowledgement, snooze or resolution;
- provider financial account integrations;
- financial writes, payments, transfers, trading or investment execution;
- database schema changes or migrations;
- production deployment.

Those remain outside the 4.1.4 on-demand read-only intelligence contract.
