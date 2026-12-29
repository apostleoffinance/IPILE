# Billing and subscription management

## Paystack integration

The Family plan is NGN 15,000 per month and uses a Paystack recurring plan. Paid entitlements are granted only after a server-to-server verification or a valid signed webhook confirms the payment.

### Server configuration

Set these variables in the backend secret manager (Render staging first):

- `PAYSTACK_BILLING_ENABLED` — explicit kill switch for new paid checkout; keep `false` until sandbox acceptance is complete. Turning it off pauses new checkouts but does not disable signed webhooks, payment verification or cancellation for existing subscriptions while provider credentials remain configured.
- `PAYSTACK_SECRET_KEY` — Paystack test key in staging; live secret only after explicit production approval.
- `PAYSTACK_WEBHOOK_SECRET` — current dedicated webhook signing secret; required when enabling billing in production.
- `PAYSTACK_WEBHOOK_SECRET_PREVIOUS` — optional previous signing secret during Paystack's rotation overlap; remove it after the overlap ends.
- `PAYSTACK_FAMILY_PLAN_CODE` — recurring Family plan code created in the matching Paystack dashboard environment.
- `PAYSTACK_CALLBACK_URL` — absolute HTTPS callback URL, normally `https://<frontend-host>/billing/callback`.
- `BILLING_TOKEN_ENCRYPTION_KEY` — Fernet URL-safe base64 key used to encrypt Paystack's subscription email token at rest.

Generate an encryption key in a trusted operator environment with:

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

Never commit, log or paste any of these secrets. Test and live Paystack keys/plan codes must never be mixed.

### Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/billing` | Household plan, subscription status and recent payments |
| `POST /api/v1/billing/checkout` | Owner-only server-side Paystack checkout initialization |
| `GET /api/v1/billing/verify/{reference}` | Owner-only server-to-server verification of the checkout reference |
| `POST /api/v1/billing/cancel` | Owner-only subscription renewal cancellation |
| `POST /api/v1/billing/webhook` | Verify Paystack `Paystack-Signature` (legacy `x-paystack-signature` fallback) and process provider lifecycle events |
| `POST /api/v1/billing/plan` | Pilot-only direct plan change; cannot grant paid access |

### Security and accounting controls

- The modern `Paystack-Signature` is verified over the timestamp plus exact raw request body, with a 300-second replay window, constant-time comparison and support for current/previous secrets during rotation. The deprecated `x-paystack-signature` fallback verifies HMAC-SHA512 over the raw body with `PAYSTACK_SECRET_KEY`.
- Checkout reference, expected amount (kobo), currency, status and household mapping are checked before activating a plan.
- A browser redirect never grants paid entitlements; the callback calls the server verification endpoint.
- Payments, subscriptions and provider events are persisted. Provider event keys have a unique constraint and duplicate webhook delivery is idempotent.
- If a valid charge arrives before its subscription linkage exists, the event is persisted as pending and the endpoint returns 503 so Paystack retries; the pending event is reprocessed after the subscription is linked.
- Subscription email tokens are encrypted with Fernet. They are not returned to the frontend or included in audit details.
- Business and household money are unaffected by billing transactions.
- Billing state changes are audit logged.
- Failed, pending, reversed, refunded, past-due, canceling and canceled states do not silently become active. A failed renewal pauses paid access until a signed successful `charge.success` renewal, matched to the stored customer and plan with amount/currency validation, restores it.
- New paid checkout requires `PAYSTACK_BILLING_ENABLED=true`; the switch defaults to false even when provider credentials are present. Existing subscriptions can still be reconciled and canceled while checkout is disabled.
- A canceled/expired subscription cannot be reactivated by an older out-of-order charge event.
- Paid access is removed when Paystack confirms subscription disablement or a verified reversal/refund.

### Paystack events handled

- `charge.success`
- `charge.failed` — marks a pending checkout as failed; a later server verification can still confirm a genuine successful payment.
- `subscription.create`
- `subscription.not_renew`
- `subscription.disable`
- `invoice.create` — retained as a provider event. `invoice.update` is a secondary reconciliation source when it contains a successful paid transaction; `charge.success` remains the primary successful-charge event.
- `invoice.payment_failed`
- `charge.dispute.create`
- `refund.processed`

Unknown events are retained as ignored event records; no entitlement change is made.

## Sandbox acceptance checklist

Run with Paystack test credentials and a dedicated synthetic household:

1. Initialize checkout and confirm the authorization URL and reference are stored.
2. Complete a test payment and confirm server verification activates only the initiating household.
3. Confirm wrong amount, currency, reference or payment status cannot activate a plan.
4. Confirm an invalid signature returns 401.
5. Deliver the same signed event twice; the second delivery must be a no-op.
6. Deliver disable before an older charge event; the old event must not reactivate the subscription.
7. Exercise payment failure, renewal success, cancellation, dispute and refund events.
8. Confirm cancellation encrypts/decrypts the provider token only server-side.
9. Confirm viewer/member/advisor roles cannot start checkout, verify payments or cancel.
10. Reconcile the provider dashboard against persisted payments and subscriptions.

## Launch gate

The code path is implemented, but paid billing is **not enabled for commercial use** until Paystack test-mode acceptance passes, the live plan and pricing are approved, webhook delivery is verified, refund/cancellation policy is published, and production secrets are configured. The live cutover requires a separately approved low-value transaction and reversal test.

The feature flag defaults to off. No Paystack credentials or provider-side plan have been configured by this repository change.