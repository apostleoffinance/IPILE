# Operational readiness — IPÌLẸ̀

**Purpose:** prove that the service can be operated safely, recover household data, detect failures, handle support, and meet its stated privacy and billing obligations.

This document distinguishes implementation from live operational evidence. A green build is not proof of a backup, restore, alert delivery, legal compliance, or payment settlement. The production observations below were recorded on 2026-11-19 and have not been independently reverified for this Phase 6 review; treat them as historical until an operator refreshes the evidence.

## Baseline production observations (2026-11-19; superseded by newer evidence in Sections 8–9)

| Area | Observed evidence | Status |
|---|---|---|
| API hosting | Render service `IPILE`, Free plan, one instance, public HTTPS URL, auto-deploy from `main` | Running; capacity/reliability review required |
| Database | Neon project `ipile` (`rough-wave-86185521`), AWS `us-east-2`, PostgreSQL 18, default `production` branch, database `neondb`. Render production environment now uses the Neon `ipile_app` runtime role and separate owner/migration URL. Render deployment `dep-dbvi2ol9el5s739qsdl0` is live; migrations `0001` through `0016` completed; Render HEAD readiness probe returned 200. | **Connected and migrated**; live public GET probe still to be independently verified |
| Backup schedule | One manual Neon snapshot (`ipile-before-first-migration-2026-11-19`) was created before initial schema migration. Neon reports 6-hour history retention. Scheduled snapshot creation is unavailable for this project on its current plan; no daily schedule or post-migration snapshot is configured. | **Release blocker** |
| Restore | No isolated restore from the production snapshot has been completed. Current production schema has 45 tables, migration head `0016_import_mailboxes`, and zero households/users/accounts/transactions. | **Release blocker** |
| Application monitoring | Render provides service logs, deploy events and resource metrics. API middleware emits request IDs and structured request/error logs. | Partially implemented |
| External error reporting | Optional Sentry integration and sensitive-data scrubbing are implemented; no production DSN or alert delivery evidence has been verified. | **Release blocker until configured and test alert delivered** |
| Privacy | Household isolation, export, soft-delete, session security and audit logging are implemented. A public privacy notice and operational retention schedule are required. | Documentation/action required |
| Support | Authenticated support-ticket creation and per-user ticket listing exist. No staffed response SLA or customer-facing escalation channel has been verified. | Operational owner required |
| Billing | Paystack checkout, server-side verification, HMAC-SHA512 webhook verification, idempotent events, encrypted cancellation tokens and subscription lifecycle are implemented. Provider configuration, sandbox acceptance, refund/cancellation policy and live cutover remain pending. | **Paid billing is not ready for commercial use** |

## 1. Database durability and backups

### Required controls

- Use a managed PostgreSQL production database with encrypted storage and TLS connections.
- Confirm the database referenced by the production service's `DATABASE_URL`; never copy its value into tickets, logs, CI output or documentation.
- Enable automated daily backups at minimum and point-in-time recovery (PITR) where supported.
- Target pilot recovery objectives: **RPO ≤ 24 hours** and **RTO ≤ 4 hours**. Tighten these before general availability.
- Retain at least 7 daily restore points and 4 weekly restore points, subject to provider capability and data-minimization requirements.
- Restrict backup access to designated operators; record access and restore activity.
- Back up application configuration and secrets separately in an approved secret manager. Do not store secrets in the database dump or repository.
- Alert on backup failures, missing backup points, storage exhaustion and failed restores.

### Restore drill

Run only against an isolated restore target, never over the live production database.

1. Record source database identity (provider, project/instance, region), backup timestamp and backup identifier.
2. Restore to a new isolated database/branch.
3. Run schema/migration verification and read-only smoke checks.
4. Compare table counts and representative household/account/transaction totals against a pre-backup manifest. Do not export customer PII into CI artifacts.
5. Verify two-household isolation against the restored dataset.
6. Start a staging API against the restored database and verify readiness, login, account listing, transaction listing and export.
7. Record RPO, elapsed restore time, operator, evidence links, deviations and cleanup.
8. Destroy the temporary restore target after evidence has been recorded and approved.

### Required evidence

- Provider backup policy screenshot/export.
- Most recent successful backup timestamp and retention expiry.
- Successful isolated restore run identifier.
- Migration head and schema verification output.
- RPO/RTO calculation and sign-off.

A local `pg_dump` command is a useful operator tool but does not prove production backups are configured.

## 2. Monitoring and error reporting

### Existing controls

- Every API response carries `X-Request-Id`.
- Request middleware logs method, path, status and duration; unhandled exceptions include stack traces.
- Render service logs, deploy events, CPU and memory metrics are available.

### Required production alerts

| Signal | Trigger | Response |
|---|---|---|
| Availability | Readiness fails for 2 consecutive checks | Page operator; inspect DB and migrations |
| Server errors | 5xx rate > 2% for 5 minutes or 5xx spike | Triage by request ID |
| Latency | p95 API latency > 1.5s for 10 minutes | Inspect slow queries and resource pressure |
| Database | Connection failures, pool exhaustion, storage > 80% | Page operator |
| Backups | Expected backup missing or failed | Page operator; do not wait for restore request |
| Deployments | Build/deploy failure or unhealthy post-deploy readiness | Roll back or stop rollout |
| Security | Repeated auth failures, rate-limit spikes, unexpected admin actions | Security review |

Thresholds are initial pilot defaults and must be tuned from real traffic.

### Error reporting requirements

- Configure the optional Sentry integration with `SENTRY_DSN` and a low `SENTRY_TRACES_SAMPLE_RATE` before public release.
- Send unhandled exceptions and release/environment identifiers.
- Do not send request bodies, passwords, session cookies, CSRF tokens, payment secrets, bank statements, account numbers or financial descriptions.
- Disable default user/PII capture. Scrub sensitive headers, query strings and request context.
- Set alert routing to a monitored operator channel; verify an actual test alert reaches its recipient.
- Document access, retention and deletion for error events.

## 3. Privacy and data governance

- Publish a privacy notice before public onboarding.
- Explain controller/operator identity, categories of data, purposes, lawful basis, processors, international transfers, retention, user rights, security contact and complaint route.
- Collect only data required to provide household finance features.
- Do not collect or store bank login credentials; statement files/imports and financial records are sensitive.
- Use HTTPS in transit, managed database encryption at rest, least-privilege database access and restricted operator access.
- Keep audit events separate from diagnostic logs; avoid sensitive payloads in either.
- Define retention and deletion for accounts, transactions, imports, support tickets, audit logs, backups and error reports.
- Ensure household export and deletion workflows are documented. Soft deletion is not the same as immediate erasure from backups.
- Review vendors and cross-border processing before production launch.
- Complete a Nigeria Data Protection Act / NDPC compliance review with qualified counsel or a privacy professional. This document is not legal advice or a compliance certification.

## 4. Support operations

### Existing product capability

Authenticated users can create support tickets and view their own tickets. Ticket records are user-scoped.

### Required before launch

- Assign a named support owner and backup owner.
- Publish a monitored support email or in-product contact route.
- Define severity and response targets (suggested pilot: critical access/data incident acknowledgement within 4 business hours; normal questions within 2 business days).
- Provide ticket status, ownership, response history and escalation process.
- Never ask customers to send passwords, one-time codes, full bank credentials or unredacted statements through ordinary email.
- Create incident runbooks for account lockout, suspected cross-household exposure, incorrect balances, import errors and data deletion requests.
- Test a support request end-to-end and confirm an operator receives and responds to it.

## 5. Billing and payments

The Phase 7/8 expansion implements Paystack recurring checkout, server-side transaction verification, timestamped Paystack-Signature verification over the raw body with a replay window and secret rotation, plus legacy X-Paystack-Signature fallback, provider-event idempotency, unique provider transaction IDs, encrypted subscription tokens, recurring renewal handling, failed-payment recovery, cancellation, dispute/refund state handling and household-scoped billing history. New paid checkout is disabled by default and requires `PAYSTACK_BILLING_ENABLED=true` plus complete provider configuration. Production additionally requires `PAYSTACK_WEBHOOK_SECRET`; the modern `Paystack-Signature` header is preferred, with the deprecated `x-paystack-signature` accepted only as a compatibility fallback.

The code implementation is not commercial acceptance. Before charging customers, operators must:

- Run the complete Paystack test-mode checkout, verification, recurring renewal, failed-payment, cancellation, dispute and refund scenarios against a synthetic staging household.
- Reconcile provider transactions, payment references, amounts, currency and subscription status against persisted records.
- Approve Family pricing, currency, tax treatment, renewal disclosures, refund/cancellation policy and customer receipts/records.
- Verify webhook delivery and retries from the Paystack dashboard; prove duplicate and out-of-order events cannot grant or revoke access incorrectly.
- Complete a separately approved live cutover and low-value transaction/reversal test.

Keep `PAYSTACK_BILLING_ENABLED=false` until all sandbox and commercial gates are signed off. Provider credentials alone do not enable new paid checkout. No live billing activation is claimed.

## 6. Release decision

A release is **GO** only when:

- [ ] Production database identity is confirmed and owned by the IPÌLẸ̀ production service.
- [ ] Automated backups and retention are enabled and evidenced.
- [ ] An isolated restore drill passes and meets RPO/RTO.
- [ ] Availability/error/latency/database/backup alerts reach a monitored owner.
- [ ] Sentry is configured with sensitive-data scrubbing and a test alert is received by the on-call owner.
- [ ] Privacy notice and retention schedule are approved and published.
- [ ] Support owner, contact channel and response targets are active.
- [ ] Billing is either fully implemented and tested or paid features remain disabled and clearly described as pilot-only.
- [ ] Release acceptance suite passes against two or more independent households.
- [ ] No open critical/high security, privacy, data-integrity or isolation defects remain.

## Evidence log

| Date | Control | Evidence | Result | Owner |
|---|---|---|---|---|
| 2026-11-19 | Render service inspection | One Free web service; no Render Postgres instance in connected workspace | Observed | Release engineering |
| 2026-11-19 | Application telemetry | Request IDs and structured logs in code; Render logs/events/metrics accessible | Partial | Release engineering |
| 2026-11-19 | Neon production connection | Project `ipile`, `rough-wave-86185521`, branch `production`, database `neondb`; Render runtime/migration URLs configured without exposing secrets | Connected | Release engineering |
| 2026-11-19 | Database migration | Render deployment `dep-dbvi2ol9el5s739qsdl0` live; Alembic `0001`–`0016`; root HEAD readiness returned 200; seed disabled; 45 tables; zero household data | Passed | Release engineering |
| 2026-11-19 | Runtime database privileges | `ipile_app` can read household data, has schema USAGE, and does not have schema CREATE; default DML/sequence privileges configured for migration-created objects | Passed | Database operator |
| 2026-11-19 | Pre-migration snapshot | Manual snapshot `ipile-before-first-migration-2026-11-19` created before schema bootstrap | Created; not a post-migration restore test | Database operator |
| 2026-11-19 | Neon scheduled backups | Scheduled snapshot API returned `backup schedule creation is not enabled for this project`; project history retention is 6 hours | **Not passed** | Database operator |
| 2026-11-19 | Backup/restore | No IPÌLẸ̀ backup schedule or restore evidence verified | **Not passed** | Database operator |
| 2026-11-19 | Billing | Plan switching and webhook stub only | **Not paid-ready** | Product/finance |


## 7. Deployment governance and traffic controls

### Deployment workflow

The repository's Cloudflare production workflow is manual-only, checks out `main`, serializes production deployments, runs dependency audit, typecheck, frontend tests, Worker build and dry-run, then deploys once. It targets the GitHub Actions environment named `production`.

Repository administrators must configure that environment with:
- Required reviewer approval before a deployment job can access production secrets.
- Deployment branch restrictions limited to `main`.
- Environment-scoped `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets.
- A monitored owner responsible for approval and rollback.

The workflow file cannot enforce required reviewers by itself. Confirm the environment settings in GitHub before enabling a production deployment.

### Backend deployment guard

The 2026-11-19 Render observation recorded the API service as auto-deploying from `main`, and the backend Dockerfile runs `alembic upgrade head` during container startup. Both settings must be reverified before merging changes to `main`. If Render still auto-deploys from `main`, a merge can trigger a production backend deployment and migrations; disable auto-deploy or use an approved release process before merging code that must not reach production.

### Authentication rate limiting

The current API rate limiter stores counters in process memory and derives client identity from proxy-forwarded headers. This is not a durable multi-instance limiter, and forwarded headers are only trustworthy when the origin is protected so clients cannot spoof them. Before scaling beyond one trusted application instance or exposing authentication endpoints to untrusted direct-origin traffic:
- Establish and document the trusted proxy/origin boundary.
- Use a shared rate-limit store or managed edge rate limiting with explicit per-action policies.
- Test spoofed forwarding headers, parallel requests, process restarts and multi-instance behavior.
- Confirm 429 responses and Retry-After behavior without logging credentials or request payloads.

These controls remain release-readiness items; CI does not prove the live Render, GitHub environment, backup, monitoring or proxy configuration.


## 8. Phase 6 live verification — 2026-11-25

This section supersedes older observations only where it explicitly records a newer observation. It is an evidence log, not a GO decision.

| Control | Live evidence on 2026-11-25 | Result |
|---|---|---|
| Render auto-deploy | Production `IPILE`, staging `ipile-staging-api-v2`, and legacy staging `ipile-staging-api` all report `autoDeploy=no` / `autoDeployTrigger=off`. | **Passed** |
| Staging release | Render deploy `dep-dc3hc8afngtc73e0osv0` for commit `a830a85cd9a3500483289614892c077e93ae0e16` reached `live`; build and deploy events succeeded. | **Passed** |
| Staging migration | Staging Neon branch `br-bitter-term-bex566zc` reports `0022_bank_reconciliation`; startup logs show migrations 0017–0022 completed. | **Passed** |
| Production migration boundary | Production Neon branch `br-mute-rice-bedagamw` remains at `0016_import_mailboxes`. No production migration or deploy was triggered. | **Passed — unchanged** |
| Production API health | Render service is configured as live, but the connected inspection path could not retrieve an external HTTP response from the public health endpoints. | **Not independently verified** |
| Render health check | Service metadata reports no configured Render `healthCheckPath`. | **Action required** |
| Automated backup schedule | Neon snapshot schedule is empty. Attempt to configure a daily schedule returned `backup schedule creation is not enabled for this project`. | **Blocked by current Neon project/plan** |
| Manual snapshot capacity | Project has one manual snapshot, `ipile-before-first-migration-2026-11-19`. A new snapshot request returned `snapshots limit exceeded`. Existing snapshot predates schema bootstrap and is not a usable current recovery point. | **Release blocker** |
| Restore drill | Existing pre-migration snapshot restored successfully to isolated branch `ipile-restore-drill-2026-11-25`, but the restored branch contains zero public tables and no `alembic_version`. This proves the provider restore operation only; it does **not** prove recovery of current application data/schema. | **Failed acceptance / release blocker** |
| Safety clone | A no-compute clone of the current production branch was created and reached `ready`: `ipile-prod-safety-clone-2026-11-25` (`br-mute-dawn-be0f06fq`). It is an isolated copy, not a scheduled backup or tested application restore. | **Partial mitigation only** |
| Branch protection | Neon refused to protect the production branch because the current plan has reached its protected-branch limit. | **Blocked by plan quota** |
| GitHub deployment governance | Repository rulesets endpoint returns an empty list. Branch-protection inspection returned 403 for the connected GitHub integration; required reviewers and environment branch restrictions could not be independently verified or configured through this connection. | **Not verified / admin action required** |
| Sentry | Code supports Sentry and strips request bodies, cookies, query strings, user data and sensitive headers. No live test event/alert delivery evidence was available. | **Not verified / release blocker** |
| Support | Support-ticket endpoints exist, but no named primary/backup owner, monitored response channel or staffed SLA was evidenced. | **Not verified / release blocker** |
| Privacy | `docs/PRIVACY_NOTICE_DRAFT.md` remains a draft requiring controller identity, contact, retention schedule, vendor review and qualified Nigerian privacy review. | **Not approved / release blocker** |
| Billing (historical review) | At the time of the earlier review, payment provider integration was not implemented and the pilot-only entitlement guard was the active control. This is superseded by the Paystack integration documented in `docs/BILLING.md` and `docs/PHASE_7_8_EXPANSION.md`. | **Current Paystack sandbox and live cutover gates remain pending** |

### Required operator actions before production GO

1. Upgrade or reconfigure the Neon project so it supports automated backups/snapshots, sufficient retention, and a protected production branch. Create a fresh post-migration snapshot after the migration plan is approved.
2. Perform a restore drill from a fresh snapshot into an isolated database/branch with compute enabled. Verify the restored Alembic head, representative table counts, household isolation, and staging API readiness. Record RPO/RTO.
3. Configure the Render production and staging health-check path to `/health`; independently probe `/health/live` and `/health` after deployment.
4. Configure GitHub's `production` environment with required reviewers and a `main`-only deployment branch policy using an administrator-capable GitHub account. Confirm settings in the UI/API.
5. Configure Sentry production DSN and alert routing, then trigger a synthetic exception and capture proof that the monitored operator receives the alert. Recheck event scrubbing.
6. Assign named support primary and backup owners, publish a monitored contact channel, and test an end-to-end support ticket.
7. Complete the privacy notice, data retention schedule, processor/transfer review and qualified NDPA/NDPC review before publication.
8. Keep billing in pilot mode until Paystack test-mode checkout, signature verification, idempotency, subscription lifecycle, cancellation, refund/dispute handling and provider reconciliation have passed staging acceptance. Live secrets and commercial activation require separate approval.

**Production release decision on 2026-11-25: NO-GO.** The successful staging rollout does not authorize production deployment or migrations.

## 9. Direct revalidation — 2026-11-25 (after PRs #33 and #34)

The following facts were re-queried from the connected Render, Neon and GitHub integrations. This section is the latest evidence snapshot and supersedes older statements above when the same control is covered.

### Hosting and release state

| Control | Revalidated evidence | Result |
|---|---|---|
| Render services | Production service `IPILE` (`srv-damvst142hec73cmkbv0`), staging v2 (`srv-dc03v37f3r2c738k4hi0`), and legacy staging (`srv-dc03n7uc6qcc73b299vg`) all report `autoDeploy=no` and `autoDeployTrigger=off`. | **Passed — no push-triggered deploys** |
| Production service deploy | Latest production deploy remains live from 2026-11-20, commit `274e5bcd616e272b933758e2be6baf4e80b941c8`. No newer production deploy was triggered. | **Production untouched** |
| Staging v2 | Deploy `dep-dc3hc8afngtc73e0osv0` is live from commit `a830a85cd9a3500483289614892c077e93ae0e16`. | **Passed** |
| Render health-check setting | Production, staging v2 and legacy staging all still report an empty `healthCheckPath`. The services' configuration has not been changed. | **Action required** |
| HTTP health probes | The connected Render/GitHub inspection interfaces did not provide an external HTTP probe. Direct public endpoint verification could not be completed in this session. | **Unverified** |

The backend already exposes `GET /health/live` (process liveness) and `GET /health` (database connectivity plus Alembic-head readiness). Render should use `/health` for its service health check. A configured Render health path and a successful external HTTP response are separate pieces of evidence; neither is inferred from the route existing in source.

### Neon database and recovery state

| Control | Revalidated evidence | Result |
|---|---|---|
| Project plan | Neon project `ipile` (`rough-wave-86185521`) reports subscription `free_v3`; history retention is 21,600 seconds (6 hours). | **Below target recovery capability** |
| Production schema | Read-only query of `alembic_version` returns `0016_import_mailboxes`; catalog inspection shows the application tables. | **Confirmed — production remains at 0016** |
| Staging schema | Read-only query of `alembic_version` returns `0022_bank_reconciliation`. | **Confirmed — staging is at 0022** |
| Snapshot inventory | Exactly one project snapshot is listed: `snap-odd-dawn-bezn2axh`, `ipile-before-first-migration-2026-11-19`, created 2026-11-19 16:13:10 UTC. | **Not a current recovery point** |
| Automatic snapshot schedule | Production branch schedule is an empty array. | **Blocked / not configured** |
| Production branch protection | Production branch `br-mute-rice-bedagamw` reports `protected=false`. An attempt to enable protection was rejected because the project reached its protected-branch quota. No other branch protection was removed. | **Blocked by plan quota** |
| Restore drill target | `ipile-restore-drill-2026-11-25` (`br-noisy-lake-beow46i4`) was restored from the November 19 snapshot. Catalog inspection returned only the `public` schema and no tables. | **Failed — unusable recovery point** |
| Production safety clone | `ipile-prod-safety-clone-2026-11-25` (`br-mute-dawn-be0f06fq`) exists and is ready, but no compute endpoint was available for schema inspection. | **Partial mitigation; not a verified restore** |

The snapshot history is six hours, not the 24-hour RPO target stated in this document. The project currently has no daily schedule, and its only manual snapshot predates the application schema. Production recovery remains a hard release blocker.

### GitHub deployment governance

- The repository integration reports admin permissions on `apostleoffinance/IPILE`, but branch-protection inspection returns HTTP 403 (`Resource not accessible by integration`). The GitHub rulesets collection was previously observed empty.
- Required reviewers and main-only deployment restrictions for the GitHub `production` environment remain unverified. The connected integration does not expose the environment-protection settings endpoint.
- The production Cloudflare workflow remains `workflow_dispatch`-only, checks out `main`, and targets the `production` environment. A follow-up code change now requires an explicit dispatch input and checks both backend health endpoints before it changes the Cloudflare secret or deploys the frontend. CI regression tests cover these safeguards.
- Render's production backend deploy is a separate manual operation. Its Docker startup command still runs `alembic upgrade head` before Uvicorn; therefore a manual production backend deploy also executes migrations. Do not trigger it without an explicit release decision that names both the deployment and migration scope.

### Additional verification — 2026-11-25 (current safety clone)

The safety clone was rechecked after provisioning a dedicated minimum-size read-write compute endpoint. Read-only catalog queries against both production and the clone returned the same current schema evidence:

- Production branch `br-mute-rice-bedagamw`: Alembic revision `0016_import_mailboxes`, 45 public base tables.
- Safety clone `br-mute-dawn-be0f06fq`: Alembic revision `0016_import_mailboxes`, 45 public base tables.
- Clone compute endpoint `ep-spring-lake-beajfxk3` reached `active`.

This establishes that the current safety clone has the same migration head and table count as production at the time of inspection. It is **not** a restore-from-backup drill, does not prove row-level completeness or application-level recovery, and is not a substitute for a retained snapshot or scheduled backup. No customer-row contents were queried.

Capacity was tested again without deleting or replacing the existing snapshot:

- Creating a fresh production snapshot still fails with `snapshots limit exceeded`.
- Configuring a daily production snapshot schedule still fails with `backup schedule creation is not enabled for this project`.
- The only retained project snapshot remains the 2026-11-19 pre-schema snapshot.

Render production request logs returned no entries for `/health` or `/health/live` in the inspected window. This is not an HTTP probe and does not establish endpoint health. The production Render service still has an empty health-check path.

### Operator evidence still required

- **Neon plan/capacity:** an account owner must enable a plan/project configuration that permits current scheduled backups, adequate retention, and protected production branches. Then create a post-schema snapshot and complete an isolated restore drill, including schema, representative row-count checks, household isolation, and measured RPO/RTO.
- **Render configuration:** set the production service health-check path to `/health` in the Render dashboard (the connected Render integration exposes no service-update operation for this field). Repeat for staging if appropriate. Then issue and record successful external GETs to `/health/live` and `/health`.
- **GitHub environment:** an administrator must configure and verify required reviewers and `main`-only deployment restrictions for the `production` environment. The connected GitHub integration cannot read or write those environment-protection settings.
- **Sentry:** supply the production Sentry DSN through the secret manager/Render environment, configure a monitored alert destination, and prove delivery with a synthetic event. The repository's code scrubbing is not proof of live delivery.
- **Support:** appoint primary and backup responders, publish a monitored support address/channel, set a response target, and test an end-to-end ticket.
- **Privacy:** controller identity, privacy contact, actual vendor/transfer inventory, retention schedule and qualified Nigerian privacy review require the responsible legal/business owners. Do not invent these values or publish the draft without approval.

### Remaining release blockers

1. Upgrade/reconfigure Neon to provide a current backup schedule, sufficient retention/snapshot capacity and production branch protection; then create a post-schema recovery point.
2. Restore that new recovery point into an isolated branch with compute enabled, verify current schema and representative tables, run household-isolation checks, and record measured RPO/RTO.
3. Set Render's health-check path to `/health` for production and staging services; run successful public GET probes for both `/health/live` and `/health`.
4. An administrator must configure and verify GitHub `production` environment required reviewers and a `main`-only branch policy. The PR code guard is additional protection, not a substitute for the environment rule.
5. Configure Sentry production DSN and alert routing, then deliver and acknowledge a synthetic test alert with PII scrubbing verified.
6. Name support primary and backup owners, activate a monitored contact channel and response SLA, and test delivery and response.
7. Complete controller identity/contact, retention periods, actual vendor and international-transfer review, and qualified Nigerian privacy review; publish only after approval.
8. Paystack lifecycle code is now implemented in the Phase 7/8 expansion. Keep paid billing disabled until provider test credentials/plan code are configured and sandbox, reconciliation and cancellation acceptance pass.

**Current release decision: NO-GO.** No production deployment or production migration has been performed or authorized. A separate, explicit approval must be requested after every blocker has evidence and before any production deployment or migration begins.



## 10. Business expansion and production scale gate (2026-12-29)

### Direct provider revalidation — 2026-12-29

A read-only Neon inspection of project `ipile` (`rough-wave-86185521`, AWS `us-east-2`, PostgreSQL 18) found:

- Project history retention is 21,600 seconds (6 hours).
- Production branch `br-mute-rice-bedagamw` is `ready`, is the default branch, and reports `protected=false`.
- Staging branch `br-bitter-term-bex566zc` (`ipile-staging`) is `ready`.
- Staging Alembic revision is `0030_connect_wealth_history`; production Alembic revision is `0028_gmail_sync_diagnostics`.
- Both production and staging automatic snapshot schedules are empty.
- The only listed project snapshot is the manual `ipile-before-first-migration-2026-11-19`, created before application schema migration. It is not a current recovery point.
- The old `ipile-restore-drill-2026-11-25` branch is archived and marked restored from that pre-migration snapshot; the historical inspection found no usable application tables in that restored branch.

The new Phase 7/8 migrations `0031_business_reporting_indexes` and `0032_paystack_billing` have not been applied to either live branch. Apply them only to staging after CI/migration smoke passes and explicit staging-deployment approval. Do not apply them to production as part of this PR.

**Backup/restore remains a hard NO-GO:** the current Neon project has no automatic snapshot schedule, only six-hour history retention, no current manual snapshot, and no measured current-schema restore evidence. Enabling scheduled backups, increasing retention/snapshot capacity or changing branch protection may require a Neon plan change and can affect cost; obtain the account owner's approval before making provider-side changes.



The Phase 7/8 expansion adds multi-business consolidated cash-flow reporting, income-source expectation-versus-actual reporting, strict household/business account separation, business activity audit events and additional reporting indexes. See `docs/PHASE_7_8_EXPANSION.md`.

The following are implementation artifacts, not live evidence:

- Read-only staging load profile: `ops/load/k6-staging-smoke.js`. Run only against staging with a dedicated synthetic user; never point it at production without a separately approved capacity exercise.
- Incident response procedure: `docs/INCIDENT_RESPONSE.md`.
- Existing database backup/restore procedure: `docs/BACKUP_RESTORE.md`.
- Existing security controls and dependency/migration CI: `docs/SECURITY_CHECKLIST.md` and `.github/workflows/ci.yml`.

**Outstanding release gates (not yet verified):**

1. CI backend tests, lint, frontend typecheck/tests/build and PostgreSQL migration smoke on the Phase 7/8 branch.
2. Cloudflare staging build and authenticated UI acceptance.
3. Multi-household/role acceptance and independent security/penetration testing.
4. k6 staging run with p95 and error-rate output retained as evidence.
5. Provider confirmation of daily backup/PITR policy, retention and encrypted access; isolated restore drill with measured RPO/RTO.
6. Sentry DSN, alert routing and a delivered test alert; named on-call ownership.
7. Incident tabletop for tenant exposure and database recovery.
8. Paystack checkout, server-side verification, signed webhooks, event idempotency, cancellation and subscription lifecycle code are implemented. Provider test credentials/plan code, sandbox acceptance, live cutover approval and commercial policy remain external gates; paid plans must remain commercially disabled until these pass.

Do not interpret repository test definitions, a passing build or the existence of a runbook as proof that an external provider control has been enabled or exercised. No production rollout or backup/restore drill is claimed by this code change.
