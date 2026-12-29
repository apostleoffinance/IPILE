# Phase 7–8 expansion implementation

**Branch:** `feat/phase-7-8-business-expansion-production-readiness`  
**Base:** `main` after Phase 5/6 PR #181 was merged; the Phase 7/8 branch also retains the original Phase 5/6 implementation history.  
**Purpose:** extend the existing business and production-hardening foundations without replacing the household ledger or tenancy model.

> The repository's original `IMPLEMENTATION_ROADMAP.md` already marks its numbered Phase 7 (Business) and Phase 8 (Analytics) complete. This document records the additional, broader Phase 7/8 scope requested for Business and Household Expansion and Production Readiness. It does not rewrite the historical phase tracker or claim a production certification.

## Phase 7 — Business and Household Expansion

### Implemented in this change

- **Multi-business reporting:** `GET /api/v1/businesses/reports/consolidated` consolidates period activity across every active business in the selected household.
- **Business cash flow:** `GET /api/v1/businesses/{business_id}/cash-flow` reports operating inflows/outflows, operating net cash flow, capital contributions, owner withdrawals, financing net cash flow and total net cash flow.
- **Period controls:** reports accept `period_start` and `period_end`, default to month-to-date, reject inverted ranges and cap ranges at 367 days.
- **Multi-account businesses:** all active accounts linked to a business contribute to its current business cash balance and equity calculation.
- **Income-source reporting:** `GET /api/v1/income/sources/summary` compares normalised monthly expected income by source with cleared household income received during the requested period. Business revenue remains outside household income.
  - The report now includes expected-period totals (recurring run-rate prorated to the selected dates; one-off sources use their due date) so period actuals are not compared with a monthly-only denominator.
- **Business dashboard:** `/business/reports` presents the consolidated business cash-flow view; the business workspace supports switching between multiple businesses.
- **Governance and audit:** business creation, employee creation and business transaction posting write audit events. Business books and reports remain owner/partner-only.
- **Strict account boundaries:** household accounts cannot be converted into business cash by attaching them to a business. Business operating activity must use an account linked to that business. Capital contributions must originate in a household-owned account; withdrawals must return to a household-owned account.
- **Query performance:** migration `0031_business_reporting_indexes` adds household/business/date indexes for reporting and an active income-source index.

### Accounting and separation invariants

1. Business revenue and business expenses are recorded in business books, not as household income/expense transactions.
2. Capital contribution and withdrawal are financing movements between household and business accounts; they are not operating revenue or lifestyle expense.
3. Business-linked accounts are forced out of household Safe to Spend, including when an owner later edits account flags. Household net-worth inclusion remains a separate account-level setting.
4. Consolidated business reports consolidate businesses within one household only; they do not silently merge household ledger totals.
5. The report labels current cash as a present-day balance, not a historical period-end balance.
6. All business and income-source queries are scoped by the authenticated household context.
7. Monetary calculations use Decimal/Numeric values; no floating-point arithmetic is used for ledger totals.

### Existing capabilities retained

The platform already includes business entities, employee records, business transactions, family capital invested/withdrawn, business P&L, multiple household income sources, member roles, personal/shared account scopes, household contributions and financial governance. This extension builds on those capabilities rather than duplicating them.

## Phase 8 — Production Readiness and Scale

### Implemented foundations retained or extended

- Household tenancy is selected through authenticated membership and `X-Household-Id`; business routes enforce owner/partner access.
- New tests cover cross-household business isolation, viewer denial, account separation, business cash-flow arithmetic and income-source reporting.
- CI already defines backend lint/tests, frontend typecheck/unit tests/production build, dependency audits, PostgreSQL migration smoke and release-acceptance tests.
- Runtime health endpoints distinguish liveness from readiness and verify database connectivity and migration-head parity.
- Request middleware emits request IDs and structured timing/status logs; optional Sentry reporting scrubs request bodies, cookies, query strings, user identity and sensitive headers.
- Existing backup/restore and security checklists are retained. A read-only k6 load-test script and incident response runbook are added alongside this document.

### Release gates that cannot be certified from repository changes alone

- Execute CI and the Cloudflare staging build on this branch; resolve every failure.
- Run migration `0031` against a PostgreSQL staging database and verify all heads.
- Run authenticated staging acceptance for at least two households and owner/partner/member/viewer/advisor roles.
- Perform a security review and independent penetration test; code-level tests are not a substitute.
- Execute the k6 smoke/load profile against staging with a dedicated synthetic account and record p95/error-rate evidence.
- Confirm managed database daily backups/PITR, retention, encryption and access policy with the database provider.
- Complete an isolated restore drill and measure actual RPO/RTO.
- Configure Sentry and monitored alert routing; deliver a test alert and verify response ownership.
- Confirm incident on-call, severity definitions, customer communications and rollback owner.
- Paystack was selected as the initial payment provider because the current Family plan is NGN-denominated. Checkout, server-side transaction verification, timestamped `Paystack-Signature` verification over the exact raw body (300-second replay window and current/previous secret rotation), legacy `x-paystack-signature` fallback, idempotent event records, encrypted subscription tokens, recurring renewal, invoice-update reconciliation fallback, cancellation and subscription lifecycle states are implemented. New paid checkout is disabled by default and requires `PAYSTACK_BILLING_ENABLED=true` in addition to complete provider credentials. Provider credentials alone do not expose paid checkout. Existing subscriptions can still be reconciled and canceled while new checkout is disabled. Paid billing remains disabled commercially until staging acceptance, live plan/pricing approval and production secrets are configured.
- Do not deploy to production or enable paid plans solely because code is merged.

## API acceptance examples

```http
GET /api/v1/businesses/reports/consolidated?period_start=2026-12-01&period_end=2026-12-31
GET /api/v1/businesses/{business_id}/cash-flow?period_start=2026-12-01&period_end=2026-12-31
GET /api/v1/income/sources/summary?period_start=2026-12-01&period_end=2026-12-31
```

Expected report semantics:

- Operating net cash flow = revenue − expenses − payroll.
- Financing net cash flow = capital contributions − owner withdrawals.
- Net cash flow = operating net cash flow + financing net cash flow.
- Expected monthly income = source expected amount normalised by its recurrence frequency.
- Actual household income = cleared or reconciled household income transactions only.

## Verification status

| Gate | Status |
|---|---|
| Implementation committed to feature branch | Done |
| New automated tests authored | Done; execution pending |
| PostgreSQL migration authored | Done; staging execution pending |
| Frontend reporting dashboard authored | Done; build/typecheck pending |
| CI backend/frontend/migration checks | Pending |
| Cloudflare staging build | Pending |
| Staging tenant/role acceptance | Pending |
| Independent security audit / penetration test | Pending |
| Staging load test | Pending |
| Provider backup and isolated restore evidence | Pending |
| Sentry alert delivery and incident drill | Pending |
| Paystack checkout, payment verification, signed webhook, cancellation and subscription lifecycle | Implemented; provider configuration and sandbox execution pending |
| Production rollout | Not authorised or performed |

**Completion rule:** do not mark this expansion production-ready until all applicable release gates have recorded evidence.