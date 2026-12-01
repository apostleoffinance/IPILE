# Gmail provider acceptance fixtures

The JSON file contains deterministic regression cases for OPay, UBA, GTBank and PiggyVest, plus non-transaction controls.

**Important provenance:** the current samples are synthetic, representative test messages assembled from formats already discussed in the codebase. They are not exported from real customer inboxes and must not be described as real-world evidence.

Before production acceptance, add consented and anonymised original messages for each provider. Preserve the original MIME shape, field labels, row/cell boundaries, amount/currency formatting, date format and transaction reference structure. Remove names, email addresses where unnecessary, account numbers, phone numbers, addresses, balances that are not required by the test, OTPs, tokens and any other personal or authentication data. Keep the expected parsed result alongside each fixture.

Never commit raw customer emails or unredacted inbox exports.
