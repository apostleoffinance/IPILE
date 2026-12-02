# Gmail reliability and rejected-alert recovery

## Provider trust and search
The Gmail sender-domain list includes the supported providers: OPay (opay-nigeria.com), UBA (ubagroup.com), GTBank (gtbank.com), Zenith (zenithbank.com), Access Bank (accessbankplc.com) and PiggyVest (piggyvest.com). Additional domains may be configured with GMAIL_ALLOWED_SENDER_DOMAINS.

Provider-domain membership is not sufficient by itself: Gmail ingestion still requires an aligned dmarc=pass result for the sender domain. Sender domains are matched as exact domains or subdomains; lookalike suffixes are not trusted.

## Operational endpoints
All endpoints require an authenticated household owner or partner, except the existing OAuth and cron endpoints.

- GET /api/v1/imports/gmail/providers: supported and effective sender domains.
- GET /api/v1/imports/gmail/diagnostics: status totals, rejection categories, sender-domain distribution and rejected Gmail messages that have a Gmail message ID and can be retried.
- POST /api/v1/imports/gmail/reprocess/preview: read-only dry run. Body supports limit (1–100), received_from, and received_to.
- POST /api/v1/imports/gmail/reprocess: applies the same selection only when confirm: true is supplied.

## Recovery semantics and safety
1. Rejected Gmail message bodies are not stored. Recovery re-fetches the original message from Gmail using the existing read-only OAuth connection.
2. The dry-run preview reports parseable messages, duplicates and rejection/fetch reasons without changing any import job.
3. Applying recovery updates the original rejected import job in place. Successfully parsed alerts become pending_review; they are never automatically posted to the ledger, even if the household has an automation preference enabled.
4. If the transaction identity already exists in the ledger or another pending review job, the rejected job becomes ignored with a duplicate reason.
5. If parsing or sender verification still fails, the job remains rejected and its safe category/reason plus attempt timestamp are updated.
6. No email body, raw MIME, refresh token or access token is written to import diagnostics.
7. Retry is bounded to 100 jobs per request. Use a narrow date window for large backlogs and repeat until the preview returns no candidates.

## Staging acceptance checklist
- Verify all six supported sender domains are returned by the providers endpoint.
- Confirm the connected Gmail account receives test alerts from each provider and that the From domain aligns with Google's DMARC result.
- Test Zenith debit and Access Bank credit through the full Gmail sync path, not only direct parser tests.
- Run preview against existing rejected jobs. Compare preview amounts/directions/dates against the original provider notifications.
- Apply recovery only after review. Confirm recovered items enter manual review and ledger balances remain unchanged.
- Run preview and sync again to verify duplicates are not re-created.
- Confirm diagnostics explain rejection categories and sender-domain distribution.
- Keep a redacted acceptance record with commit SHA, staging deployment ID, provider, message received time, expected/actual fields and outcome. Never attach raw email bodies, account numbers, OTPs, tokens or unredacted screenshots.

## Limitations
A Gmail message that has been permanently deleted, moved outside the connected account, or is no longer accessible to the read-only OAuth connection cannot be recovered by this workflow. Such messages remain rejected with a safe fetch-error reason. Provider allowlisting does not prove a bank has sent a message; aligned DMARC and review controls remain required.