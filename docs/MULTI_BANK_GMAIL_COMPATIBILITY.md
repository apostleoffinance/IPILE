# IPÌLẸ̀ Multi-Bank Gmail Compatibility

## Compatibility policy

A provider being present in the sender registry means only that its sender domain can be classified. It does **not** mean its transaction email template is supported.

A provider is marked:

- **Supported** — end-to-end regression coverage exists for transaction amount, direction and date, plus currency where the source message explicitly supplies it.
- **Partially supported** — limited provider-specific handling exists, but there is not yet an end-to-end MIME fixture set.
- **Unsupported** — sender identification only. Messages use the generic parser; uncertain or incomplete messages are rejected into the existing manual-review workflow.

## Current evidence matrix

| Provider | Type | Status | Samples | Current evidence |
|---|---|---:|---:|---|
| OPay | Fintech | Supported | 1 | Transfer/debit, amount, NGN, transaction date, balance exclusion |
| UBA | Bank | Supported | 2 | Debit and credit, amount, currency, date, balance exclusion |
| GTBank | Bank | Supported | 2 | GeNS debit and credit, labelled amount, value date, balance exclusion |
| PiggyVest | Fintech | Partial | 0 full MIME | Limited Flex Wallet direction rule only |
| Zenith Bank | Bank | Unsupported | 0 | Sender identification only |
| Access Bank | Bank | Unsupported | 0 | Sender identification only |
| FirstBank | Bank | Unsupported | 0 | Sender identification only |
| Fidelity Bank | Bank | Unsupported | 0 | Sender identification only |
| FCMB | Bank | Unsupported | 0 | Sender identification only |
| Stanbic IBTC | Bank | Unsupported | 0 | Sender identification only |
| Sterling Bank | Bank | Unsupported | 0 | Sender identification only |
| Wema Bank | Bank | Unsupported | 0 | Sender identification only |
| Union Bank | Bank | Unsupported | 0 | Sender identification only |
| Moniepoint | Fintech | Unsupported | 0 | Sender identification only |
| Kuda | Fintech | Unsupported | 0 | Sender identification only |

The supported sample counts refer to the anonymised provider-template regression cases already present in `test_gmail_real_eml_templates.py`. They are not a claim that every version or product of a provider's alert template has been validated.

## Parsing and review rules

1. Resolve sender domains through exact or subdomain matching. Lookalike domains must not match.
2. Sender identity never supplies transaction amount, currency, direction or date.
3. Use the generic semantic parser for unknown/unvalidated providers. It requires explicit transaction evidence and rejects conflicting direction, ambiguous amounts, missing/invalid transaction dates and other unresolved fields.
4. Exclude balances, fees, taxes, rewards and other non-transaction monetary fields from transaction amount selection.
5. Preserve the existing inbound-email duplicate checks and household-scoped manual review workflow.
6. Do not post uncertain messages. The existing household automation policy remains an independent gate.
7. The authenticated `GET /api/v1/imports/providers/compatibility` endpoint returns the evidence matrix without exposing customer email content.

## Fixture contribution checklist

For each new provider, add real anonymised `.eml` samples before changing its status to supported. Keep the original MIME structure and relevant headers/HTML/plain-text alternatives. Remove names, account numbers, email addresses, references, message IDs, tokens and tracking identifiers. Include, where available:

- debit and credit alerts;
- internal and external transfers;
- transaction amount and currency;
- fees/taxes separately from the transaction amount;
- current, available and ledger balances;
- transaction date/time and email delivery date;
- duplicate/forwarded copies and conflicting or malformed examples.

Do not create synthetic examples and describe them as real provider evidence. Tests may use synthetic edge cases, but the evidence matrix must continue to distinguish them from real anonymised MIME samples.
