# Phase 4.1.4 Steps 5–8 — Implementation and Acceptance Record

**Implementation branch:** `feat/phase-4-1-4-recommendations-assistant-ui-acceptance`  
**Release status:** Code submitted for review; CI and staging acceptance are pending.  
**Safety boundary:** On-demand, read-only analysis only. No financial execution, persistence, scheduled monitoring or notifications.

## Step 5 — Deterministic recommendation engine

- Recommendations are selected by fixed rule-code templates in `app.services.forecast_intelligence`.
- Each recommendation includes a stable reference, triggering risk reference, one or more evidence references, confidence, rationale and recommendation text.
- Recommendations require an explicit user decision and are marked `execution_status=not_executed` and `read_only=true`.
- No numeric benefit is promised. No transfer, payment, credit, borrowing, asset liquidation or investment execution is recommended.
- Recommendations are absent when no supported risk with evidence is triggered.

## Step 6 — Assistant integration

- Fixed allowlisted tool: `get_forecast_intelligence`.
- Owner/partner only, strict argument validation, supported horizons only, no household/member/account IDs and no user-supplied thresholds.
- Calls the private complete forecast-analysis input, not the public 500-event response or assistant's 12-event forecast projection.
- Applies the privacy sanitizer and a 12,000-byte hard limit. If compaction is needed, lower-priority risks are removed with dependent recommendations and evidence; truncation is disclosed. A payload that still cannot fit fails closed.
- Forecast-risk intent routing selects the tool before model completion.
- Deterministic fallback renders only returned risk and linked evidence facts; model responses continue through the existing verified-tool response validator.

## Step 7 — Frontend

- The Forecast page requests intelligence for the currently selected 7/30/90/180/365-day horizon.
- Displays summary, coverage status, risk severity, explanations, dates, confidence, affected amount, evidence references, recommendations and limitations.
- Distinguishes no triggered deterministic rules from an unavailable intelligence response.
- Recommendations are presented as suggestions requiring a household decision; no execution control is exposed.

## Step 8 — Acceptance plan

### Backend tests

Run from the repository's backend directory:

```bash
ruff check app tests
pytest -q tests/test_forecast_intelligence.py tests/test_cash_flow_forecast.py
pytest -q tests/test_assistant_tools.py tests/test_assistant_orchestration.py
```

Then run the full backend CI test and lint jobs.

### Frontend tests

Run from the frontend directory:

```bash
npm run typecheck
npm test
npm run build
```

Use the exact scripts available in `frontend/package.json`; if script names differ, use the repository's CI commands rather than inventing replacements.

### Required acceptance evidence

- [ ] All supported horizons return deterministic results for identical database state and as-of date.
- [ ] Repeated calls produce identical risk references, recommendation references and evidence references.
- [ ] Every recommendation resolves to an existing risk and all its evidence references resolve.
- [ ] Owner and partner can access the API/tool; member, viewer and advisor cannot access the owner/partner-only intelligence.
- [ ] Unknown tool arguments and unsupported horizons are rejected.
- [ ] Provider tool result is at most 12,000 UTF-8 bytes; truncation never leaves orphaned recommendations or evidence references.
- [ ] API and assistant results declare `read_only=true` and `persisted=false`.
- [ ] Before/after database snapshots show no mutation to transactions, accounts, recurring templates, obligations, occurrences, contributions or allocations.
- [ ] Frontend typecheck, tests and production build pass.
- [ ] Authenticated staging checks verify the endpoint and role boundaries on the reviewed commit.
- [ ] Staging deploy is live on the reviewed commit and the forecast UI renders the returned risks/evidence/coverage.
- [ ] Phase 4.1.3 acceptance is independently green.

### Release boundary

No migration is required by these changes. Do not deploy to production. Staging deployment should occur only after CI and review; production remains unchanged until Phase 4.1.3 and 4.1.4 acceptance evidence is green and a production release is separately authorised.
