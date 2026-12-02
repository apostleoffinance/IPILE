"""Regression tests derived from the user's five real, anonymised .eml templates."""

from __future__ import annotations

import base64
from datetime import date
from decimal import Decimal

import pytest

from app.services.email_imports import parse_bank_alert
from app.services.gmail import extract_message

SAMPLES = [
    {
        "provider": "opay",
        "sender": "OPay <no-reply@opay-nigeria.com>",
        "subject": "Transfer Successful",
        "html": """
        <html><body>
          <p>Dear CUSTOMER,</p>
          <p>Your transfer of <strong>₦11,313.00</strong> is successful.
          Your available balance is <strong>₦101,845.99</strong>.</p>
          <table>
            <tr><td>Transfer Details:</td></tr>
            <tr><td>Name:</td><td>REDACTED BENEFICIARY</td></tr>
            <tr><td>Bank:</td><td>Access Bank</td></tr>
            <tr><td>Account Number:</td><td>XXXXXX5815</td></tr>
            <tr><td>Amount:</td><td>₦11,313.00</td></tr>
            <tr><td>Transaction No.:</td><td>REDACTED-TRANSACTION-ID</td></tr>
            <tr><td>Transaction Date:</td><td>Dec 1st, 2026 09:01:17</td></tr>
          </table>
        </body></html>
        """,
        "amount": "11313.00",
        "currency": "NGN",
        "direction": "expense",
        "date": date(2026, 12, 1),
    },
    {
        "provider": "uba",
        "sender": "UBA.Alert@ubagroup.com",
        "subject": "UBA CREDIT Transaction Notification",
        "html": """
        <html><body><p>This is to inform you that a transaction has occurred on your account.</p>
        <table>
          <tr><td>Account Name</td><td>REDACTED CUSTOMER</td></tr>
          <tr><td>Transaction Type</td><td>CREDIT ALERT</td></tr>
          <tr><td>Transaction Amount</td><td>37,000.00</td></tr>
          <tr><td>Transaction Currency</td><td>NGN</td></tr>
          <tr><td>Account Number</td><td>XXX..XXX</td></tr>
          <tr><td>Transaction Narration</td><td>Transfer from REDACTED CUSTOMER</td></tr>
          <tr><td>Transaction Remarks</td><td>REDACTED-REFERENCE</td></tr>
          <tr><td>Date and Time</td><td>01-Dec-2026 10:13</td></tr>
          <tr><td>Available Balance</td><td>39,696.43</td></tr>
          <tr><td>Cleared Balance</td><td>39,696.43</td></tr>
        </table></body></html>
        """,
        "amount": "37000.00",
        "currency": "NGN",
        "direction": "income",
        "date": date(2026, 12, 1),
    },
    {
        "provider": "uba",
        "sender": "UBA.Alert@ubagroup.com",
        "subject": "UBA DEBIT Transaction Notification",
        "html": """
        <html><body><p>This is to inform you that a transaction has occurred on your account.</p>
        <table>
          <tr><td>Account Name</td><td>REDACTED CUSTOMER</td></tr>
          <tr><td>Transaction Type</td><td>DEBIT ALERT</td></tr>
          <tr><td>Transaction Amount</td><td>53.75</td></tr>
          <tr><td>Transaction Currency</td><td>NGN</td></tr>
          <tr><td>Account Number</td><td>XXX..XXX</td></tr>
          <tr><td>Transaction Narration</td><td>CARD MAINT. QTR2 2026</td></tr>
          <tr><td>Transaction Remarks</td><td>REDACTED-REFERENCE</td></tr>
          <tr><td>Date and Time</td><td>02-Dec-2026 03:18</td></tr>
          <tr><td>Available Balance</td><td>3,311.12</td></tr>
          <tr><td>Cleared Balance</td><td>3,311.12</td></tr>
        </table></body></html>
        """,
        "amount": "53.75",
        "currency": "NGN",
        "direction": "expense",
        "date": date(2026, 12, 2),
    },
    {
        "provider": "gtbank",
        "sender": "GeNS <noreply@gtbank.com>",
        "subject": "GeNS Transaction Alert [Credit: NGN 2,500.00]",
        "html": """
        <html><body>
          <p>07-Mar-2022</p>
          <p>We wish to inform you that a Credit transaction occurred on your account.</p>
          <p>The details of this transaction are shown below:</p>
          <p>Account Number : XXXXXX2720</p>
          <p>Transaction Location : E-CHANNELS</p>
          <p>Description : TRANSFER BETWEEN CUSTOMERS</p>
          <table><tr><td>Amount</td><td>:</td><td>NGN 2,500.00</td></tr></table>
          <table><tr><td>Value Date</td><td>:</td><td>07-Mar-2022</td></tr></table>
          <p>Remarks : REDACTED-REFERENCE</p>
          <p>Time of Transaction : 07-Mar-2022 05:59</p>
          <p>Current Balance : NGN 9,281.68</p>
          <p>Available Balance : NGN 8,178.48</p>
        </body></html>
        """,
        "amount": "2500.00",
        "currency": "NGN",
        "direction": "income",
        "date": date(2022, 3, 7),
    },
    {
        "provider": "gtbank",
        "sender": "GeNS <noreply@gtbank.com>",
        "subject": "GeNS Transaction Alert [Debit: 48,200.00]",
        "html": """
        <html><body>
          <p>16-Apr-2021</p>
          <p>We wish to inform you that a Debit transaction occurred on your account.</p>
          <p>The details of this transaction are shown below:</p>
          <p>Account Number : XXXXXX2720</p>
          <p>Transaction Location : E-CHANNELS</p>
          <p>Description : NIBSS Instant Payment Outward</p>
          <table><tr><td>Amount</td><td>:</td><td>48,200.00</td></tr></table>
          <table><tr><td>Value Date</td><td>:</td><td>16-Apr-2021</td></tr></table>
          <p>Remarks : REDACTED-REFERENCE</p>
          <p>Time of Transaction : 06:53</p>
          <p>Current Balance : 48.47</p>
          <p>Available Balance : 48.47</p>
        </body></html>
        """,
        "amount": "48200.00",
        "currency": None,
        "direction": "expense",
        "date": date(2021, 4, 16),
    },
]


def _gmail_api_message(sample: dict, index: int) -> dict:
    encoded = base64.urlsafe_b64encode(
        sample["html"].encode("utf-8")
    ).decode("ascii").rstrip("=")
    return {
        "id": f"sanitised-template-{index}",
        "internalDate": "1796130000000",
        "payload": {
            "mimeType": "text/html",
            "headers": [
                {"name": "From", "value": sample["sender"]},
                {"name": "Subject", "value": sample["subject"]},
                {"name": "Date", "value": "Tue, 1 Dec 2026 10:00:00 +0000"},
            ],
            "body": {"data": encoded},
        },
    }


@pytest.mark.parametrize("sample", SAMPLES, ids=[
    "opay-transfer",
    "uba-credit",
    "uba-debit",
    "gtbank-credit",
    "gtbank-debit",
])
def test_real_provider_html_template_extracts_transaction(sample: dict) -> None:
    index = SAMPLES.index(sample)
    message = extract_message(_gmail_api_message(sample, index))
    row = parse_bank_alert(
        sender=message["from"],
        subject=message["subject"],
        body=message["body"],
        email_date=message["date"],
        message_id=message["message_id"],
    )

    assert row.amount == Decimal(sample["amount"])
    assert row.currency == sample["currency"]
    assert row.type == sample["direction"]
    assert row.date == sample["date"]


@pytest.mark.parametrize("sample", SAMPLES, ids=[
    "opay-transfer",
    "uba-credit",
    "uba-debit",
    "gtbank-credit",
    "gtbank-debit",
])
def test_real_provider_templates_do_not_use_balances_as_transaction_amount(sample: dict) -> None:
    message = extract_message(_gmail_api_message(sample, SAMPLES.index(sample)))
    row = parse_bank_alert(
        sender=message["from"],
        subject=message["subject"],
        body=message["body"],
        email_date=message["date"],
    )
    assert row.amount == Decimal(sample["amount"])
    assert row.amount not in {
        Decimal("101845.99"),
        Decimal("39696.43"),
        Decimal("3311.12"),
        Decimal("9281.68"),
        Decimal("8178.48"),
        Decimal("48.47"),
    }


# These fixtures preserve the line breaks observed in the original MIME parts.
# They intentionally do not reproduce the compressed, same-line HTML fixtures
# above: Gmail's text/plain alternatives and HTML-to-text conversion frequently
# place each table cell on a separate line.
MULTILINE_MIME_SAMPLES = [
    {
        "id": "opay-plain-mime",
        "sender": "no-reply@opay-nigeria.com",
        "subject": "Transfer Successful",
        "body": """Your transfer of
₦11,313.00
is successful.
Your available balance is
₦101,845.99.
Transfer Details:
Amount:
₦11,313.00
Transaction Date:
Dec 1st, 2026 09:01:17""",
        "amount": "11313.00", "currency": "NGN",
        "direction": "expense", "date": date(2026, 12, 1),
    },
    {
        "id": "uba-debit-html-text",
        "sender": "UBA.Alert@ubagroup.com",
        "subject": "UBA DEBIT Transaction Notification",
        "body": """Transaction Type |
DEBIT ALERT |
Transaction Amount |
53.75 |
Transaction Currency |
NGN |
Date and Time |
02-Dec-2026 03:18 |
Available Balance |
3,311.12 |
Cleared Balance |
3,311.12 |""",
        "amount": "53.75", "currency": "NGN",
        "direction": "expense", "date": date(2026, 12, 2),
    },
    {
        "id": "uba-credit-html-text",
        "sender": "UBA.Alert@ubagroup.com",
        "subject": "UBA CREDIT Transaction Notification",
        "body": """Transaction Type |
CREDIT ALERT |
Transaction Amount |
37,000.00 |
Transaction Currency |
NGN |
Date and Time |
01-Dec-2026 10:13 |
Available Balance |
39,696.43 |
Cleared Balance |
39,696.43 |""",
        "amount": "37000.00", "currency": "NGN",
        "direction": "income", "date": date(2026, 12, 1),
    },
    {
        "id": "gtbank-credit-plain-mime",
        "sender": "GeNS@gtbank.com",
        "subject": "GeNS Transaction Alert [Credit: NGN 2,500.00]",
        "body": """07-Mar-2022
We wish to inform you that a Credit transaction occurred on your account with us.
Description
:
TRANSFER BETWEEN CUSTOMERS
Amount
:
NGN 2,500.00
Value Date
:
07-Mar-2022
Current Balance
:
NGN 9,281.68
Available Balance
:
NGN 8,178.48""",
        "amount": "2500.00", "currency": "NGN",
        "direction": "income", "date": date(2022, 3, 7),
    },
    {
        "id": "gtbank-debit-plain-mime",
        "sender": "GeNS@gtbank.com",
        "subject": "GeNS Transaction Alert [Debit: 48,200.00]",
        "body": """16-Apr-2021
We wish to inform you that a Debit transaction occurred on your account with us.
Description
:
NIBSS Instant Payment Outward
Amount
:
48,200.00
Value Date
:
16-Apr-2021
Current Balance
:
48.47
Available Balance
:
48.47""",
        "amount": "48200.00", "currency": None,
        "direction": "expense", "date": date(2021, 4, 16),
    },
]


@pytest.mark.parametrize("sample", MULTILINE_MIME_SAMPLES, ids=lambda sample: sample["id"])
def test_real_mime_line_breaks_extract_transaction_without_using_balances(sample: dict) -> None:
    row = parse_bank_alert(
        sender=sample["sender"],
        subject=sample["subject"],
        body=sample["body"],
        email_date=None,
    )
    assert row.amount == Decimal(sample["amount"])
    assert row.currency == sample["currency"]
    assert row.type == sample["direction"]
    assert row.date == sample["date"]


@pytest.mark.parametrize(
    ("sender", "subject", "body", "expected"),
    [
        (
            "UBA.Alert@ubagroup.com",
            "UBA DEBIT Transaction Notification",
            "Transaction Type |\n"
            "DEBIT ALERT |\n"
            "Transaction Narration |\n"
            "Payment sent to merchant |\n"
            "Date and Time |\n"
            "02-Dec-2026 03:18",
            "expense",
        ),
        (
            "UBA.Alert@ubagroup.com",
            "UBA CREDIT Transaction Notification",
            "Transaction Type |\n"
            "CREDIT ALERT |\n"
            "Transaction Narration |\n"
            "Transfer from customer |\n"
            "Date and Time |\n"
            "01-Dec-2026 10:13",
            "income",
        ),
        (
            "no-reply@opay-nigeria.com",
            "Transfer Successful",
            "Your transfer of\n"
            "₦11,313.00\n"
            "is successful.\n"
            "For enquiries, contact support about deposits and withdrawals.",
            "expense",
        ),
        (
            "GeNS@gtbank.com",
            "Transaction Notification",
            "A Credit transaction occurred on your account.\n"
            "Remarks |\n"
            "Transfer to GUARANTY TRUST BANK",
            "income",
        ),
        (
            "GeNS@gtbank.com",
            "Transaction Notification",
            "A Debit transaction occurred on your account.\n"
            "Remarks |\n"
            "Payment sent to beneficiary",
            "expense",
        ),
    ],
    ids=[
        "uba-debit-narration",
        "uba-credit-narration",
        "opay-footer",
        "gtbank-credit-remarks",
        "gtbank-debit-remarks",
    ],
)
def test_direction_uses_provider_transaction_evidence_not_incidental_words(
    sender: str, subject: str, body: str, expected: str
) -> None:
    text = "\n".join((subject, body))
    from app.services.email_imports import _extract_direction

    assert _extract_direction(text, sender) == expected


@pytest.mark.parametrize(
    ("sender", "text"),
    [
        (
            "UBA.Alert@ubagroup.com",
            "UBA DEBIT Transaction Notification\n"
            "Transaction Type |\n"
            "DEBIT ALERT |\n"
            "Transaction Type |\n"
            "CREDIT ALERT |",
        ),
        (
            "alerts@example.com",
            "Transaction Type: DEBIT\n"
            "Transaction Type: CREDIT",
        ),
        (
            "alerts@example.com",
            "Transaction Type: DEBIT\n"
            "Your account has been credited NGN 5,000.00",
        ),
        (
            "alerts@example.com",
            "Your account was debited USD 20.00 "
            "and then credited USD 20.00",
        ),
        (
            "GeNS@gtbank.com",
            "GeNS Transaction Alert [Credit: NGN 2,500.00]\n"
            "A Debit transaction occurred on your account.",
        ),
    ],
    ids=[
        "uba-multiple-transaction-types-conflict",
        "generic-duplicate-type-conflict",
        "structured-vs-account-movement-conflict",
        "two-account-movements-conflict",
        "gtbank-subject-vs-body-conflict",
    ],
)
def test_direction_rejects_multiple_authoritative_conflicts(
    sender: str, text: str
) -> None:
    from app.services.email_imports import _extract_direction

    with pytest.raises(ValueError, match="conflicting authoritative"):
        _extract_direction(text, sender)


@pytest.mark.parametrize(
    ("sender", "text", "expected"),
    [
        (
            "UBA.Alert@ubagroup.com",
            "UBA DEBIT Transaction Notification\n"
            "Transaction Type |\n"
            "DEBIT ALERT |\n"
            "Transaction Narration |\n"
            "Credit received from merchant",
            "expense",
        ),
        (
            "GeNS@gtbank.com",
            "GeNS Transaction Alert [Credit: NGN 2,500.00]\n"
            "A Credit transaction occurred on your account.\n"
            "Remarks |\n"
            "Transfer to GUARANTY TRUST BANK",
            "income",
        ),
        (
            "no-reply@opay-nigeria.com",
            "Transfer Successful\n"
            "Your transfer of\n"
            "₦11,313.00\n"
            "is successful.\n"
            "For enquiries, contact support about deposits and withdrawals.",
            "expense",
        ),
        (
            "alerts@piggyvest.com",
            "Flex Wallet\n"
            "₦22.93 has been added to your Flex Wallet",
            "income",
        ),
        (
            "alerts@example.com",
            "Your account was credited USD 25.00.\n"
            "Description: Correction for previous Transaction Type: DEBIT",
            "income",
        ),
    ],
    ids=[
        "uba-debit-narration-is-not-direction",
        "gtbank-credit-remarks-are-not-direction",
        "opay-footer-is-not-direction",
        "piggyvest-flex-wallet-credit",
        "description-cannot-override-account-credit",
    ],
)
def test_direction_ignores_descriptive_text_and_preserves_provider_templates(
    sender: str, text: str, expected: str
) -> None:
    from app.services.email_imports import _extract_direction

    assert _extract_direction(text, sender) == expected


# These compact fixtures are anonymised extracts of the supplied original MIME
# messages. They retain the real provider field ordering and table separators,
# while omitting personal/account identifiers and tracking content.
def test_uba_real_debit_mime_footer_is_not_misread_as_a_credit() -> None:
    from app.services.email_imports import _extract_direction

    text = "\\n".join((
        "UBA DEBIT Transaction Notification",
        "Transaction Type |",
        "DEBIT ALERT |",
        "Transaction Amount |",
        "53.75 |",
        "Transaction Currency |",
        "NGN |",
        "Transaction Narration |",
        "CARD MAINT. QTR2 2026 |",
        "Date and Time |",
        "02-Dec-2026 03:18 |",
        "Available Balance |",
        "3,311.12 |",
        "Cleared Balance |",
        "3,311.12 |",
        "You have received this email because you are a customer of UBA.",
    ))
    assert _extract_direction(text, "UBA.Alert@ubagroup.com") == "expense"


def test_uba_received_money_still_classifies_as_credit() -> None:
    from app.services.email_imports import _extract_direction

    text = "You have received NGN 5,000.00 from a customer."
    assert _extract_direction(text, "alerts@example.com") == "income"


@pytest.mark.parametrize(
    ("subject", "body", "amount", "currency", "direction", "date_value"),
    [
        (
            "GeNS Transaction Alert [Debit: 48,200.00]",
            "We wish to inform you that a Debit transaction occurred on your account.\\n"
            "Description | : | NIBSS Instant Payment Outward\\n"
            "Amount | : | 48,200.00\\n"
            "Value Date | : | 16-Apr-2021\\n"
            "Current Balance | : | 48.47\\n"
            "Available Balance | : | 48.47",
            Decimal("48200.00"), None, "expense", date(2021, 4, 16),
        ),
        (
            "GeNS Transaction Alert [Credit: NGN 2,500.00]",
            "We wish to inform you that a Credit transaction occurred on your account.\\n"
            "Description | : | TRANSFER BETWEEN CUSTOMERS\\n"
            "Amount | : | NGN 2,500.00\\n"
            "Value Date | : | 07-Mar-2022\\n"
            "Current Balance | : | NGN 9,281.68\\n"
            "Available Balance | : | NGN 8,178.48",
            Decimal("2500.00"), "NGN", "income", date(2022, 3, 7),
        ),
    ],
    ids=["gtbank-debit-real-mime-extract", "gtbank-credit-real-mime-extract"],
)
def test_gtbank_real_mime_amount_field_wins_over_balances(
    subject: str,
    body: str,
    amount: Decimal,
    currency: str | None,
    direction: str,
    date_value: date,
) -> None:
    row = parse_bank_alert(
        sender="GeNS@gtbank.com",
        subject=subject,
        body=body,
        email_date=None,
    )
    assert row.amount == amount
    assert row.currency == currency
    assert row.type == direction
    assert row.date == date_value


def test_gtbank_rejects_multiple_amount_rows_instead_of_guessing() -> None:
    with pytest.raises(ValueError, match="exactly one labelled transaction Amount"):
        parse_bank_alert(
            sender="GeNS@gtbank.com",
            subject="Transaction Notification",
            body=(
                "Amount | : | 100.00\\n"
                "Amount | : | 200.00\\n"
                "Value Date | : | 16-Apr-2021\\n"
                "Current Balance | : | 48.47"
            ),
            email_date=None,
        )
