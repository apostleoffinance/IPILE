# IPÌLẸ̀ delivery extensions

This tracker records delivery milestones added after the original roadmap. Original roadmap phases 0–15 retain their existing numbering.

| Delivery phase | Scope | Status |
|---|---|---|
| 4 | Receipt intelligence and OCR | merged |
| 5 | Reconciliation and bank connectivity | merged |

## Phase 4

Receipt intelligence and OCR merged to main in commit `d19e14d6e24f9718ae53b1af41d3a30c712992ce`.

## Phase 5 — Reconciliation and bank connectivity

Merged in PR #31 as commit `83e352452aca4228202db6d00eeb99183fa4ffa8`. Post-merge backend, frontend and multi-household release-acceptance checks passed.

## Phase 5 definition of done

- CSV and selectable-text PDF statements can be previewed without ledger mutation.
- Opening/closing statement arithmetic is reported where calculable.
- Duplicate statement and provider transaction references are idempotently skipped.
- Deterministic match suggestions and conflict review are available; no automatic matching.
- Explicit manual match, post, ignore and session completion actions are household-scoped.
- Mono Connect initiation, authenticated/idempotent webhooks, data-status lifecycle, transaction sync, re-authorisation and disconnect are implemented.
- Provider IDs are encrypted; provider balances remain separate from ledger balances.
- Personal accounts are excluded; only shared household accounts may be linked/reconciled.
- Backend/frontend tests, lint, dependency audit and release acceptance pass.
- No production migration or live bank connection occurs without deployment-owner approval.


## Phase 6 — Hardening and controlled rollout

| Workstream | Scope | Status |
|---|---|---|
| Production configuration | Fail-closed validation for optional Mono credentials, Fernet encryption key and absolute HTTPS redirect | Implemented; CI verified |
| Database release gate | Empty PostgreSQL 18 migration upgrade and revision verification in CI | Implemented; CI verified |
| Deployment safety | Main-only source, serialized manual deployment, production environment gate, pre-deploy checks | Implemented in workflow; environment protection settings require operator setup |
| Operational readiness | Backup/restore, monitoring, support, privacy and billing evidence | External operator evidence required |

Production migrations and deployments are not authorized by this phase's code changes. The release decision remains NO-GO until the operational evidence in [OPERATIONAL_READINESS.md](OPERATIONAL_READINESS.md) is verified and signed off.


## Product roadmap Phase 5 — IPÌLẸ̀ Connect (extension)

**Implementation:** [PR #181](https://github.com/apostleoffinance/IPILE/pull/181) — merged to main. CI and authenticated staging acceptance remain pending.

- Existing Mono bank linking is now surfaced in the Connections UI.
- Durable bank sync run history, row counts, partial/failure states and explicit bounded retry are added.
- Provider pagination now fails visibly beyond the 20-page safety limit.
- Invalid provider rows are counted instead of silently discarded.
- Invoice OCR is distinguished from receipt OCR; reviewed invoices create one-time obligations rather than paid expense transactions.
- Existing deterministic household-aware category suggestions now apply to imported statement rows and are included in import-job diagnostics.
- Statement, provider-reference, receipt-content duplicate detection and manual reconciliation remain in place.
- Migration `0030_connect_wealth_history` adds bank sync diagnostics and invoice metadata.

## Product roadmap Phase 6 — Wealth and Investment Management (extension)

**Implementation:** [PR #181](https://github.com/apostleoffinance/IPILE/pull/181); CI and authenticated staging acceptance pending.

- Existing savings goals, contributions, assets, liabilities and monthly net-worth snapshots remain in place.
- Per-investment valuation snapshots and manual valuation updates are added.
- Investment sales release proportional cost basis and report realised gains.
- Dividends are recorded as cash income without increasing the investment's market value.
- A portfolio performance endpoint reports cost basis, unrealised/realised gains, dividends, return and investment allocation.
- Household allocation and wealth concentration/debt/stale-valuation observations are surfaced in the Wealth overview.
- Historical valuation entries do not overwrite current holding values.

See `docs/PHASE_5_6_IMPLEMENTATION.md` for architecture, API details, accounting boundaries, external prerequisites and the complete acceptance checklist.

**Release gate:** do not mark either extension complete until backend/frontend CI, PostgreSQL migration smoke, multi-household tests and authenticated staging provider/UI acceptance have passed. Mono staging credentials and test webhook delivery are required to prove live bank linking. No production migration or production deployment is included in the merged PR.


## Product roadmap Phase 7/ — Business and Household Expansion (extension)

**Implementation:** [PR #182](https://github.com/apostleoffinance/IPILE/pull/182); implementation committed, validation pending.

- Consolidated cash-flow reporting across multiple active businesses, with period filters and business-level cash-flow views.
- Expected-versus-actual household income reporting across multiple recurring income sources.
- Multiple linked business accounts contribute to business cash/equity while remaining outside household Safe to Spend.
- Private household accounts cannot be used by another member for business contributions or withdrawals.
- Business creation, employee creation and transaction posting write audit events; business reports remain owner/partner-only.
- Business workspace supports switching between multiple businesses.
- Added tenant/role/account-separation tests and migration 0031_business_reporting_indexes.

## Product roadmap Phase 8 — Production Readiness and Scale (extension)

**Implementation:** [PR #182](https://github.com/apostleoffinance/IPILE/pull/182); implementation committed, validation and operator evidence pending.

- Paystack recurring checkout, server-side payment verification, HMAC-SHA512 webhook verification, idempotent provider events, encrypted subscription tokens, cancellation and payment lifecycle state handling.
- Owner-only billing management and payment callback UI; paid access is never activated by a browser redirect.
- New migration 0032_paystack_billing persists payments, subscriptions and provider events.
- Added a read-only k6 staging profile, incident response runbook and explicit security/operations release gates.
- Existing readiness, dependency audit, request correlation, privacy-safe Sentry and backup/restore foundations are documented for operational verification.

**Release gate:** backend CI, frontend typecheck/build, PostgreSQL migration smoke, Cloudflare staging build, Paystack sandbox, authenticated multi-household/role acceptance, k6 staging run, provider backup/restore drill, alert delivery and independent security review must pass before production approval. Paystack secrets and plan code must be configured in the backend secret manager; never place them in chat or source control. No production rollout or live billing activation has been performed.
