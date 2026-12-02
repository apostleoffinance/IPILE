# Gmail provider acceptance: staging runbook

## Purpose

Validate the deployed Gmail ingestion path for OPay, UBA, GTBank, Zenith, Access Bank and PiggyVest before production sign-off. The automated fixture tests exercise the parser and the authenticated Gmail sync pipeline with deterministic synthetic messages. This runbook covers the remaining live staging checks.

## Safety and prerequisites

- Use a dedicated staging household and a dedicated test Gmail inbox.
- Connect the inbox through the normal OAuth flow; do not copy refresh tokens into tickets, fixtures or logs.
- Use bank/provider test notifications where available. If a live transaction is necessary, use a low-value controlled transaction and obtain the account holder's approval.
- Never commit raw emails, account numbers, phone numbers, personal addresses, OTPs, tokens or unredacted screenshots.
- Keep staging in `review_everything`; do not enable auto-posting for acceptance testing.
- Ensure the configured Gmail sender allowlist contains only the provider domains actually used by the test inbox.

## Provider acceptance matrix

For each provider, send or locate one debit and one credit notification where the provider supports both. PiggyVest Flex Wallet acceptance should include the wallet-credit notification.

For every message, record:

- Provider and scenario (debit/credit/wallet credit).
- Gmail message received time.
- Subject and MIME shape (plain text, HTML-only, or multipart).
- Expected amount, currency, direction, transaction date and reference.
- Actual sync outcome and extracted review row.
- Whether a duplicate sync correctly increments the duplicate count without creating another review item.

## Functional checks

1. Connect the dedicated staging Gmail inbox.
2. Trigger a sync and confirm the new test messages are scanned.
3. Confirm transaction notifications enter the review queue.
4. Confirm statements, marketing emails and account notices are recorded as ignored, not rejected transactions.
5. Compare amount, currency, direction, date and reference with the source notification.
6. Confirm available balance, fees, cashback and reference digits are not selected as the transaction amount.
7. Run sync again; confirm already-seen messages are counted as duplicates and do not create additional review rows.
8. Refresh the page and confirm sync diagnostics and review counts persist.
9. Confirm rejected messages expose a stable rejection category and safe diagnostic metadata without storing the email body.
10. Confirm no transaction is posted to the ledger while the household remains in `review_everything`.

## Evidence and sign-off

Attach only redacted evidence to the release record. For each provider, mark debit and credit separately as pass, fail or not available. Record the deployed commit SHA, staging URL, sync timestamp, scanned/queued/ignored/rejected/duplicate counts and review-row comparison.

A successful GitHub Actions deployment is deployment evidence, not provider acceptance evidence. Production sign-off requires the automated tests to pass and the live staging matrix to have no unexplained failures.

## Fixture provenance

The repository fixture matrix is synthetic and deterministic. It protects against regressions in the formats represented by those examples, but it does not establish that a real provider's current email template is supported. Add consented, anonymised original messages as separate fixtures before describing a provider as validated against real-world emails.
