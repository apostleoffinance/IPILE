# IPÌLẸ̀ incident response runbook

## Roles

Before public rollout, assign a primary incident commander, technical responder, privacy contact and backup owner. One person may cover multiple roles during the pilot, but every role must have a named owner in the operational readiness record.

## Severity

| Severity | Examples | Initial response |
|---|---|---|
| SEV-1 | Confirmed cross-household data exposure, credential compromise, financial ledger corruption, production data loss | Stop risky writes/deployments; page incident commander and privacy contact immediately |
| SEV-2 | Sustained API outage, database unavailable, failed migration, widespread login failure | Page technical responder; restore service or roll back |
| SEV-3 | Degraded reporting, delayed imports, isolated feature failure | Create incident ticket and prioritise next working day |
| SEV-4 | Cosmetic issue or low-impact support request | Normal support queue |

## First 15 minutes

1. Open an incident record; capture UTC start time, reporter, affected environment and severity.
2. Preserve request IDs, deploy SHA, relevant redacted logs and provider status. Do not copy passwords, cookies, bank credentials, full statements or payment secrets into the incident record.
3. Identify affected households, services, routes and data classes. Use aggregate identifiers and minimum necessary access.
4. For suspected data exposure or credential compromise, disable the affected integration/session or restrict the route; do not wait for a full root-cause analysis.
5. Pause production deploys and risky financial writes when integrity is uncertain.
6. Notify the incident commander and privacy contact; assess statutory/customer notification obligations with qualified counsel.

## Service recovery

- **Bad deploy:** stop rollout, compare current release SHA, roll back to the last known healthy release, verify liveness/readiness and run read-only financial smoke tests.
- **Database/migration failure:** do not blindly rerun destructive migrations. Preserve logs, verify applied migration heads and follow the isolated restore runbook.
- **Suspected tenant leak:** restrict affected endpoints, preserve audit evidence, reproduce with synthetic households, verify household filters and role guards, then require a second reviewer before reopening.
- **Incorrect balances:** pause automated processing for affected accounts, reconcile transaction ledger and account effects, preserve source records, and use an audited correcting entry rather than direct database edits.
- **Bank-provider issue:** disable or re-authorise the connection as appropriate; never ask a customer for bank login credentials.
- **Billing issue:** keep paid entitlements disabled until payment state is reconciled with the provider; never grant access based only on a client redirect.

## Communications and closure

1. Give customers a factual acknowledgement without speculating about cause or impact.
2. Provide updates at the interval agreed by the incident commander.
3. Record containment, customer impact, data classes, root cause, remediation, recovery time and any notification decision.
4. Complete a blameless post-incident review within five business days for SEV-1/SEV-2.
5. Add regression tests, update runbooks and assign remediation owners with due dates.
6. Close only when service health, data integrity, tenant isolation and customer communications are verified.

## Required drill

Before production rollout, run a tabletop for (a) cross-household exposure and (b) database restore. Record participants, scenario, decision timeline, recovery evidence, gaps and owners in `docs/OPERATIONAL_READINESS.md`.
