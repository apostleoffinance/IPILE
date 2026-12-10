# Financial idempotency and duplicate prevention

## Purpose

A financial write must be applied once even if a user double-clicks, a browser retries after a timeout, a mobile client resends after reconnecting, or two identical requests arrive concurrently. At the same time, two genuinely separate identical payments or salary receipts must remain possible.

The rule is **same idempotency key + same request = same result; same key + different request = conflict; new key = new intentional action**.

## Manual ledger writes

The `POST /api/v1/income` and `POST /api/v1/transactions` endpoints require an `Idempotency-Key` header (8–128 safe ASCII characters).

- The key is scoped to the authenticated user and household.
- A canonical SHA-256 hash binds the key to the HTTP method, route and normalized request payload.
- A reused key with a different payload returns HTTP 409 and does not change balances.
- A completed request replays the original HTTP status and response body, with `Idempotency-Replayed: true`.
- A concurrent request with the same key is serialized by a database uniqueness constraint. It either replays the committed response or receives a retryable HTTP 409 while the original is in flight.
- The idempotency record and ledger transaction/account balance effects are committed in the same database transaction. A rollback therefore removes both.
- Records are retained as durable financial-operation receipts; they are not expired on a short cache TTL.

The frontend generates a key once per logical submission, blocks repeated clicks synchronously, disables the submit control while saving, and retains the key for a retry of the exact same payload. Editing the payload generates a new key. Pending keys are kept in session storage so a page refresh after an uncertain network response can safely retry.

The endpoints require a key to prevent unprotected legacy clients from silently creating duplicate ledger entries. Any future voice, mobile, automation or external integration must generate one stable key per confirmed user action and reuse it for retries.

## Imported transaction de-duplication

Imported transactions already carry provider/statement `external_id` values. Migration `0029_financial_idempotency` adds a partial unique index on active `(household_id, external_id)` pairs. The database is the final authority when two imports race after their preflight lookups.

When a concurrent import loses the uniqueness race, that row is classified as skipped/duplicate rather than a failed row. Soft-deleted transactions do not block a later legitimate re-import of the same external reference.

The migration deliberately does not delete, merge, or reverse historical duplicate ledger rows. Before creating the unique index it checks for existing active duplicate references and aborts with example household/reference pairs if any exist. Resolve such records with a reviewed, auditable reconciliation before retrying the migration.

Preflight query:

```sql
SELECT household_id, external_id, COUNT(*) AS record_count
FROM transactions
WHERE external_id IS NOT NULL AND deleted_at IS NULL
GROUP BY household_id, external_id
HAVING COUNT(*) > 1
ORDER BY record_count DESC;
```

## What this does not do

- It does not deduplicate transactions merely because amount, date, account and description look alike. Identical real-world recurring income and expenses are valid.
- It does not change the existing review-before-posting policy for bank statement extraction.
- It does not infer whether two different external provider IDs represent the same economic event.
- It does not replace provider webhook event IDs, statement task IDs or the transactional outbox. Those workflows retain their own source-specific idempotency boundaries.

## Acceptance tests

The backend suite covers:

1. Same income key and payload returns the same transaction ID and changes the account balance once.
2. Same key with a changed amount returns HTTP 409 and does not apply another balance effect.
3. Two identical income entries with different keys are both accepted.
4. Direct transaction creation replays the same result and balance effect once.
5. Malformed keys are rejected.

Before enabling voice capture, also run PostgreSQL concurrency tests with simultaneous requests using the same key, apply migration 0029 against a production-like database after the duplicate preflight, and verify that statement import retries still count duplicate rows as skipped.
