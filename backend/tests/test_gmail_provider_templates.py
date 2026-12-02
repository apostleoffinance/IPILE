"""Regression tests for provider-specific bank-alert templates."""

from decimal import Decimal

import pytest

from app.services.email_imports import parse_bank_alert


@pytest.mark.parametrize(
    ("sender", "subject", "body", "expected_amount", "expected_direction"),
    [
        (
            "OPay <no-reply@opay-nigeria.com>",
            "Transfer Successful",
            """Dear CUSTOMER,
Your transfer of ₦3,500.00 is successful. Your available balance is ₦1,452.99.

Transfer Details:
Name: POS Transfer - RECIPIENT
Bank: MONIE POINT
Account Number: 0000000000
Amount: ₦3,500.00
Transaction No.: OPY2612010201345259196431
Transaction Date: Dec 1st, 2026 19:38:23""",
            "3500.00",
            "expense",
        ),
        (
            "OPay <no-reply@opay-nigeria.com>",
            "Money received",
            """You received NGN 12,500.00 from a customer.
Your available balance is NGN 58,212.99.
Transaction Date: 01-Dec-2026 13:10
Reference: OPY2612010202""",
            "12500.00",
            "income",
        ),
    ],
)
def test_opay_transfer_templates_extract_transaction_not_balance(
    sender: str,
    subject: str,
    body: str,
    expected_amount: str,
    expected_direction: str,
) -> None:
    row = parse_bank_alert(
        sender=sender,
        subject=subject,
        body=body,
        email_date="Wed, 2 Dec 2026 19:38:23 +0000",
    )

    assert row.amount == Decimal(expected_amount)
    assert row.currency == "NGN"
    assert row.type == expected_direction
    assert row.date.isoformat() == "2026-12-01"


def test_uba_html_debit_table_extracts_amount_currency_direction_and_date() -> None:
    import base64

    from app.services.gmail import extract_message

    html = """<html><body>
    <p>This is to inform you that a transaction has occurred on your account with UBA.</p>
    <table>
      <tr><td>Account Name</td><td>CUSTOMER</td></tr>
      <tr><td>Transaction Type</td><td>DEBIT ALERT</td></tr>
      <tr><td>Transaction Amount</td><td>53.75</td></tr>
      <tr><td>Transaction Currency</td><td>NGN</td></tr>
      <tr><td>Account Number</td><td>2XX..86X</td></tr>
      <tr><td>Transaction Narration</td><td>CARD MAINT. QTR2 2026</td></tr>
      <tr><td>Transaction Remarks</td><td>130426052855001292425801</td></tr>
      <tr><td>Date and Time</td><td>02-Dec-2026 03:18</td></tr>
      <tr><td>Available Balance</td><td>3,311.12</td></tr>
      <tr><td>Cleared Balance</td><td>3,311.12</td></tr>
    </table></body></html>"""
    encoded = base64.urlsafe_b64encode(html.encode()).decode().rstrip("=")
    message = {
        "id": "uba-html-debit",
        "internalDate": "1796181517000",
        "payload": {
            "mimeType": "text/html",
            "headers": [
                {"name": "From", "value": "UBA.Alert@ubagroup.com"},
                {"name": "Subject", "value": "UBA DEBIT Transaction Notification"},
                {"name": "Date", "value": "Wed, 2 Dec 2026 03:18:37 +0000"},
            ],
            "body": {"data": encoded},
        },
    }

    extracted = extract_message(message)
    row = parse_bank_alert(
        sender=extracted["from"],
        subject=extracted["subject"],
        body=extracted["body"],
        email_date=extracted["date"],
    )

    assert row.amount == Decimal("53.75")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date.isoformat() == "2026-12-02"


def test_uba_credit_separate_fields_extracts_transaction_amount_not_balance() -> None:
    row = parse_bank_alert(
        sender="UBA.Alert@ubagroup.com",
        subject="UBA CREDIT Transaction Notification",
        body="""Transaction Type: CREDIT
Transaction Amount: NGN 15,000.00
Transaction Currency: NGN
Transaction Narration: Transfer received
Date and Time: 01-Dec-2026 11:20
Available Balance: NGN 18,414.87""",
        email_date="Tue, 1 Dec 2026 11:20:00 +0000",
    )

    assert row.amount == Decimal("15000.00")
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date.isoformat() == "2026-12-01"


def test_gtbank_interest_credit_uses_amount_field_not_balance() -> None:
    row = parse_bank_alert(
        sender="GeNS@gtbank.com",
        subject="Transaction Notification",
        body="""We wish to inform you that a CREDIT transaction occurred on your account with us.
The details of this transaction are shown below:
Account Number: ******2720
Transaction Location: 248
Description: 0210452720:Int.Pd:01-11-2026 to 30-11-2026
Amount: NGN 0.14
Value Date: 2026-11-30
Remarks: Interest run
Time of Transaction: 9:44:55 PM
Document Number:
The balances on this account as at 9:44:55 PM are as follows:
Current Balance: NGN 23.81
Available Balance: NGN 23.81""",
        email_date="Mon, 30 Nov 2026 21:45:00 +0000",
    )

    assert row.amount == Decimal("0.14")
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date.isoformat() == "2026-11-30"


def test_zenith_debit_table_extracts_amount_and_ignores_balances() -> None:
    row = parse_bank_alert(
        sender="EbusinessGroup <ebusinessgroup@zenithbank.com>",
        subject="ZENITH BANK TRANSACTION ALERT[DEBIT:NGN53.75]",
        body="""DEBIT TRANSACTION NOTIFICATION
Friday, January 16, 2026 05:26:43 PM
Account Number | 226****549
Date of Transaction | 16/01/2026
Amount | 53.75
Value Date | 16/01/2026
Currency | NGN
Description | 2025 Qtr 4 MASTER Card Maint.Fee-2269340549
Reference Code |
Branch | FALOMO
Transaction Type | DEBIT
Available Balance | 15.68
Current Balance | 15.68""",
        email_date="Fri, 16 Jan 2026 16:54:00 +0000",
    )

    assert row.amount == Decimal("53.75")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date.isoformat() == "2026-01-16"


def test_zenith_credit_table_uses_transaction_type_field() -> None:
    row = parse_bank_alert(
        sender="EbusinessGroup <ebusinessgroup@zenithbank.com>",
        subject="ZENITH BANK TRANSACTION ALERT[CREDIT:NGN12500.00]",
        body="""CREDIT TRANSACTION NOTIFICATION
Account Number | 226****549
Date of Transaction | 16/01/2026
Amount | 12,500.00
Value Date | 16/01/2026
Currency | NGN
Description | TRANSFER FROM CUSTOMER
Transaction Type | CREDIT
Available Balance | 25,000.00
Current Balance | 25,000.00""",
        email_date="Fri, 16 Jan 2026 16:54:00 +0000",
    )

    assert row.amount == Decimal("12500.00")
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date.isoformat() == "2026-01-16"


def test_access_bank_subject_amount_with_currency_suffix_and_summary_balance() -> None:
    row = parse_bank_alert(
        sender="no_reply@accessbankplc.com",
        subject="AccessAlert Transaction Alert [Credit: 30,000.00 NGN]",
        body="""Dear CUSTOMER,
Your account has been Credited
NGN 30,000.00
Transaction Summary
A/C Number: 171******249
Account Name: CUSTOMER
Description: TRANSFER FROM CUSTOMER
Reference Number: 099MNP2412650ty
Transaction Branch: HEAD OFFICE
Transaction Date: 05-May-2024
Value Date: 05-May-2024
Available Balance: 131,730.11""",
        email_date="Sun, 5 May 2024 16:38:00 +0000",
    )

    assert row.amount == Decimal("30000.00")
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date.isoformat() == "2024-05-05"


@pytest.mark.parametrize(
    ("subject", "reference", "amount"),
    [
        (
            "Olaoluwa, ₦2.37 has been added to your Flex Wallet [CLDFN-INT-PB-12-2026]",
            "CLDFN-INT-PB-12-2026",
            "2.37",
        ),
        (
            "Olaoluwa, ₦22.93 has been added to your Flex Wallet [CLDFN-INT-12-2026]",
            "CLDFN-INT-12-2026",
            "22.93",
        ),
    ],
)
def test_piggyvest_flex_wallet_credit_subject_templates(
    subject: str, reference: str, amount: str
) -> None:
    row = parse_bank_alert(
        sender="PiggyVest <contact@piggyvest.com>",
        subject=subject,
        body="Transaction Date: 01-Dec-2026 14:05",
        email_date="Wed, 2 Dec 2026 14:05:00 +0000",
    )

    assert row.amount == Decimal(amount)
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date.isoformat() == "2026-12-01"
    assert row.external_id == f"bankref:piggyvest.com:{reference}"



def test_multipart_message_falls_back_to_complete_html_when_plain_text_is_boilerplate() -> None:
    import base64

    from app.services.gmail import extract_message

    html = """<html><body>
    <p>Dear CUSTOMER,</p>
    <p>Your transfer of ₦1,500.00 is successful. Your available balance is ₦2,024.29.</p>
    <table>
      <tr><td>Name:</td><td>POS TRANSFER - RECIPIENT</td></tr>
      <tr><td>Bank:</td><td>MONIE POINT</td></tr>
      <tr><td>Account Number:</td><td>0000000000</td></tr>
      <tr><td>Amount:</td><td>₦1,500.00</td></tr>
      <tr><td>Transaction No.:</td><td>REDACTED-REFERENCE</td></tr>
      <tr><td>Transaction Date:</td><td>Nov 28th, 2026 17:11:04</td></tr>
    </table>
    </body></html>"""
    def encode(value: str) -> str:
        return base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
    message = {
        "id": "opay-multipart-html-fallback",
        "internalDate": "1795900260000",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "OPay <no-reply@opay-nigeria.com>"},
                {"name": "Subject", "value": "Transfer Successful"},
                {"name": "Date", "value": "Sat, 28 Nov 2026 17:11:00 +0000"},
            ],
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {
                        "data": encode(
                            "This message is best viewed in HTML.\\nOPay Team"
                        )
                    },
                },
                {"mimeType": "text/html", "body": {"data": encode(html)}},
            ],
        },
    }

    extracted = extract_message(message)
    row = parse_bank_alert(
        sender=extracted["from"],
        subject=extracted["subject"],
        body=extracted["body"],
        email_date=extracted["date"],
    )

    assert "Your transfer of ₦1,500.00 is successful" in extracted["body"]
    assert row.amount == Decimal("1500.00")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date.isoformat() == "2026-11-28"


def test_multipart_message_uses_plain_text_when_both_alternatives_are_transactional() -> None:
    import base64

    from app.services.gmail import extract_message

    def encode(value: str) -> str:
        return base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
    message = {
        "id": "opay-multipart-plain-preferred",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "OPay <no-reply@opay-nigeria.com>"},
                {"name": "Subject", "value": "Transfer Successful"},
            ],
            "parts": [
                {"mimeType": "text/plain", "body": {"data": encode(
                    "Your transfer of NGN 12,310.00 is successful.\\n"
                    "Your available balance is NGN 90,411.94.\\n"
                    "Transaction Date: Nov 25th, 2026 20:48:21"
                )}},
                {"mimeType": "text/html", "body": {"data": encode(
                    "<p>Your transfer of NGN 12,310.00 is successful.</p>"
                    "<p>Your available balance is NGN 90,411.94.</p>"
                    "<p>Transaction Date: Nov 25th, 2026 20:48:21</p>"
                )}},
            ],
        },
    }
    extracted = extract_message(message)
    row = parse_bank_alert(
        sender=extracted["from"],
        subject=extracted["subject"],
        body=extracted["body"],
        email_date="Wed, 2 Dec 2026 14:00:00 +0000",
    )

    assert row.amount == Decimal("12310.00")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date.isoformat() == "2026-11-25"



def test_uba_credit_screenshot_template_extracts_labeled_currency_and_transaction_date() -> None:
    row = parse_bank_alert(
        sender="UBA.Alert@ubagroup.com",
        subject="UBA CREDIT Transaction Notification",
        body="""This is to inform you that a transaction has occurred on your account with UBA.
Account Name | CUSTOMER
Transaction Type | CREDIT ALERT
Transaction Amount | 37,000.00
Transaction Currency | NGN
Account Number | REDACTED
Transaction Narration | Transfer from CUSTOMER
Transaction Remarks | REDACTED
Date and Time | 01-Dec-2026 10:13
Available Balance | 39,696.43
Cleared Balance | 39,696.43""",
        email_date="Tue, 1 Dec 2026 10:13:00 +0000",
    )

    assert row.amount == Decimal("37000.00")
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date.isoformat() == "2026-12-01"


def test_gtbank_debit_screenshot_template_extracts_amount_without_guessing_currency() -> None:
    row = parse_bank_alert(
        sender="GeNS@gtbank.com",
        subject="GeNS Transaction Alert [Debit: 3,000.00]",
        body="""Dear CUSTOMER
Guaranty Trust Bank eNotification Service (GeNS)
We wish to inform you that a Debit transaction occurred on your account with us.
Transaction Notification
Account Number | REDACTED
Transaction Location | E-CHANNELS
Description | NIBSS Instant Payment Outward
Amount | 3,000.00
Value Date | 17-Apr-2021
Remarks | REDACTED
Time of Transaction | 11:24
Current Balance | 1,348.47
Available Balance | 1,298.47""",
        email_date="Sat, 17 Apr 2021 11:38:00 +0000",
    )

    assert row.amount == Decimal("3000.00")
    # The source alert has no currency code or symbol. Preserve the amount
    # for review, but do not silently infer NGN from the sender domain.
    assert row.currency is None
    assert row.type == "expense"
    assert row.date.isoformat() == "2021-04-17"


def test_gtbank_credit_screenshot_template_extracts_ngn_and_value_date() -> None:
    row = parse_bank_alert(
        sender="GeNS@gtbank.com",
        subject="GeNS Transaction Alert [Credit: NGN 173.70]",
        body="""Dear CUSTOMER
Guaranty Trust Bank eNotification Service (GeNS)
We wish to inform you that a Credit transaction occurred on your account with us.
Transaction Notification
Account Number | REDACTED
Transaction Location | E-CHANNELS
Description | NEFT TRANSFER
Amount | NGN 173.70
Value Date | 23-Mar-2022
Remarks | REDACTED
Time of Transaction | 07:21
Current Balance | NGN 11,068.88
Available Balance | NGN 2,965.68""",
        email_date="Wed, 23 Mar 2022 07:18:00 +0000",
    )

    assert row.amount == Decimal("173.70")
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date.isoformat() == "2022-03-23"
