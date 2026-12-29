# Phase 5 and Phase 6 — IPÌLẸ̀ Connect and Wealth Management

**Implementation branch:** `feat/phase-5-6-connect-and-wealth-management`  
**Pull request:** [#181](https://github.com/apostleoffinance/IPILE/pull/181)  
**Status:** Implementation prepared for CI and authenticated staging acceptance  
**Migration:** `0030_connect_wealth_history`  
**Provider boundary:** Mono bank connectivity remains dependent on valid Mono credentials, redirect configuration, webhook secret and encryption key. No broker or investment custodian market-data provider is configured by this change.

## Executive summary

Phase 5 makes incoming financial data observable, reviewable and recoverable. Phase 6 turns the household ledger and manually valued holdings into a more complete and explainable view of household wealth.

Existing provider, import, reconciliation, receipt OCR, goals, assets, liabilities, net-worth and investment foundations are extended rather than replaced.

## Phase 5 — IPÌLẸ̀ Connect

### 5.1 Bank account connections

- Activates the existing Mono hosted bank-linking and re-authorisation flow in the Money → Reconciliation & Banks → Connections screen.
- Only active shared household accounts can be linked; personal accounts remain outside shared household sync.
- Existing webhook signature validation, provider account encryption, duplicate connection protection, masked account details and disconnect/revoke behaviour are retained.
- Provider balance snapshots remain informational. They do not silently overwrite the IPÌLẸ̀ account balance.

### 5.2 Transaction synchronization

- A manual sync retrieves provider transaction pages and creates reconciliation sessions/items.
- Transactions are not automatically posted into the household ledger by the bank sync endpoint.
- Existing exact-reference duplicate detection is retained across repeated syncs.
- The provider page cap is explicit: if the provider still advertises another page after the 20-page safety limit, the sync fails rather than claiming that a truncated result is complete.
- Invalid provider rows are counted as rejected, rather than silently disappearing.

### 5.3 Durable sync history and recovery

New `bank_sync_runs` records persist:

- Household and bank connection ownership.
- Start/completion timestamps and trigger type.
- Attempt number and retry lineage.
- Fetched, staged, duplicate and rejected row counts.
- Success, partial, failed and re-authorisation-required outcomes.
- Safe error codes and user-readable error summaries.
- The reconciliation session created by a successful/partial sync.

New owner/partner endpoints:

- `GET /api/v1/bank-connections/{id}/sync-runs`
- `POST /api/v1/bank-connections/{id}/sync-runs/{run_id}/retry`

Retries are explicit, deduplicated through stable provider references and limited to three attempts in one retry chain. A re-authorisation failure is not retried as if it were a transient provider outage. Sync history is household-scoped.

### 5.4 Receipt and invoice OCR

- The existing in-memory OCR path remains the extraction engine; source files are not retained.
- Auto-detection or explicit selection distinguishes receipts from invoices.
- Invoice extraction includes invoice reference and payment due date where OCR confidence permits.
- Users can correct merchant, date, amount, currency, invoice reference and due date before confirming.
- A receipt is approved into the ledger as a paid expense.
- An invoice is recorded as a one-time household obligation, not as a paid expense. It requires a confirmed amount and due date, and its currency must match the household base currency. This avoids silently converting an unverified payable or reducing the account balance before payment.
- Invoice-to-obligation linkage makes recording idempotent. Repeated confirmation returns the existing payable rather than creating another.
- Content SHA-256 duplicate detection is retained.

### 5.5 Transaction categorisation

Statement/import rows without a provider-supplied category now use the existing deterministic, household-category-aware rules. The categoriser:

- Uses merchant/description text and transaction direction.
- Selects only an existing household category.
- Never creates a category or asks an LLM to decide authoritative ledger fields.
- Leaves unmatched rows uncategorised for review.
- Records applied suggestion names, rule reasons and confidence points in the import job result.

### 5.6 Duplicate detection and reconciliation

- Bank transactions use stable provider references.
- Statement rows use stable external references and household/account/source checks.
- Receipts/invoices use household-scoped content hashes.
- Reconciliation matching remains based on amount, currency, direction, account, date proximity and merchant similarity, with ambiguous matches requiring manual choice.
- Only explicit user confirmation posts a suggested or unmatched item to the ledger.

## Phase 6 — Wealth and Investment Management

### 6.1 Savings goals

Existing household goals, contributions and progress tracking remain the source of truth. Contributions are recorded through the existing goal workflow and are not re-counted as assets when linked to an account.

### 6.2 Investment portfolio tracking

Existing holdings and buy/sell/dividend/adjustment records are extended with:

- Per-investment valuation snapshots, date and source.
- Manual current-value updates.
- Historical valuation entries that do not overwrite the current holding value.
- A latest-valuation date and a recent per-holding valuation history.

The release does not claim live market pricing or brokerage custody integration. A user must update valuations or connect a future supported provider.

### 6.3 Investment performance reporting

New owner/partner endpoint:

- `GET /api/v1/wealth/performance`

It reports:

- Current portfolio value and remaining cost basis.
- Unrealised gain/loss.
- Realised gain/loss on sales using a proportional average-cost basis release.
- Dividend income.
- Total recorded return and simple return percentage where the denominator is available.
- Allocation by investment type and holding.
- Recent valuation history per holding.
- Existing monthly net-worth investment history.

Dividend income is recorded as cash income in the selected base-currency account and does not also inflate the investment's market value. This prevents double counting in household net worth.

### 6.4 Asset and liability overview

The existing household net-worth engine remains authoritative for assets minus liabilities. Linked accounts are not counted again as separate assets. Paid-off liabilities are excluded from debt totals. Currency conversion continues to use the household's configured base currency and the existing exchange-rate service.

### 6.5 Net-worth tracking

The existing monthly `NetWorthSnapshot` history and net-worth chart remain in place. Portfolio performance adds per-holding valuation snapshots while household net worth retains its monthly aggregate snapshots.

### 6.6 Wealth allocation insights

The performance response and Wealth overview now include:

- Household asset allocation across cash, savings, investments, business, property, vehicles and other assets.
- Investment allocation by holding type.
- Concentration observations for a dominant household asset class or a single large holding.
- Debt-to-assets warnings when recorded liabilities reach at least half of recorded assets.
- Stale valuation reminders for holdings not valued within 90 days.
- Negative recorded-return observations.

These are transparent indicators based only on recorded household data. They are not suitability assessments, investment advice or instructions to buy/sell assets.

## API and data model changes

Migration `0030_connect_wealth_history` adds:

- `bank_sync_runs` — durable bank sync lifecycle, counts, errors and retry lineage.
- `reconciliation_sessions.rejected_rows` — explicit count of malformed/unsupported provider rows.
- `receipt_documents.document_type`, `document_reference`, `due_date` and `obligation_id` — invoice classification and payable linkage.
- `investment_transactions.cost_basis_released` and `realized_gain` — investment performance accounting.
- `investment_valuation_snapshots` — per-holding dated valuations.

No external provider secret or new permission is created by the migration. Migration downgrade removes these additions.

## Security and accounting invariants

1. All bank connection and sync history reads/writes are scoped by household and connection.
2. Only owner/partner roles can link, sync, re-authorise, disconnect, reconcile and manage wealth records.
3. Provider account identifiers remain encrypted; UI exposes only masked details.
4. Bank provider balances are informational and never replace the IPÌLẸ̀ ledger balance automatically.
5. Bank sync stages reconciliation data; only user-approved reconciliation changes the ledger.
6. Invoice OCR creates an unpaid obligation, not an expense transaction.
7. OCR documents are processed in memory; only extracted metadata and hash are persisted.
8. Money calculations use Decimal and household base-currency constraints.
9. Investment dividends are cash income and do not increase holding value.
10. Historical valuation entry does not overwrite today's holding value.
11. Net-worth aggregation avoids double-counting linked accounts and linked holdings.
12. Wealth insights are read-only and never initiate financial execution.

## Acceptance checklist

### Backend
- [ ] Ruff and full pytest pass.
- [ ] Migration `0030_connect_wealth_history` upgrades an empty PostgreSQL database to head.
- [ ] Existing migration heads and health checks remain consistent.
- [ ] Bank sync history stores success, partial, failure and re-authorisation outcomes.
- [ ] Failed sync retry increments attempt and retains retry lineage; attempt 4 is rejected.
- [ ] Duplicate provider references are not duplicated across repeated syncs.
- [ ] More than 20 provider pages fails visibly instead of returning a truncated success.
- [ ] Invalid provider rows increment rejected count.
- [ ] Invoice OCR extracts reference and due date when present.
- [ ] Invoice confirmation creates exactly one one-time obligation and no paid expense.
- [ ] Receipt approval still posts one expense exactly once.
- [ ] Import categorisation uses only existing household categories and leaves ambiguous rows uncategorised.
- [ ] Investment sale releases proportional cost basis and records realised gain.
- [ ] Dividend cash is recorded once and does not increase investment market value.
- [ ] Historical valuation entries do not overwrite current holding value.
- [ ] Performance and allocation results are household-scoped and read-only.

### Frontend
- [ ] Typecheck, unit tests and production build pass.
- [ ] Connections screen shows Mono connect, sync, re-authorise, disconnect and sync history.
- [ ] Failed bank sync exposes a safe retry; re-authorisation failures offer re-authorisation instead.
- [ ] Receipt/invoice review presents the correct confirmation action and invoice due date.
- [ ] Wealth overview shows household asset allocation and explainable insights.
- [ ] Investment page shows cost basis, realised/unrealised return, dividends, allocation and manual valuation updates.

### Staging
- [ ] Mono test-mode link and webhook round-trip succeed using configured staging credentials.
- [ ] A test sync creates a reconciliation session; no ledger posting occurs before user confirmation.
- [ ] A repeated sync deduplicates previously staged provider references.
- [ ] Invoice test creates an unpaid one-time obligation and does not change account balance.
- [ ] Investment buy/sell/dividend/valuation scenarios reconcile with the performance report.
- [ ] Cross-household tests prove no sync history, documents, holdings or valuations leak between households.
- [ ] Cloudflare staging UI and Render staging API are deployed on the same reviewed commit.

## External prerequisites and explicit limitations

- Mono linking/sync cannot succeed in staging or production until the correct Mono API keys, redirect URL, webhook secret and bank-account encryption key are configured in that environment. The feature code does not fabricate credentials or claim provider connectivity without them.
- Mono provider test accounts/webhook delivery are required to prove an actual bank connection.
- Investment market prices, brokerage account imports and automatic portfolio revaluation are not included because no custodian/market-data provider and user consent are configured. Manual valuations are supported and clearly labelled.
- Investment return is a simple recorded accounting return, not a time-weighted or tax-adjusted performance calculation. It excludes fees, taxes and unrecorded external cash flows.
- Production release is separate from this implementation PR and requires explicit approval.

Do not mark Phase 5 or Phase 6 complete until CI and authenticated staging acceptance pass.
