"""Regression tests using sanitised real-world provider email structures."""

from datetime import date
from decimal import Decimal

from app.services.email_imports import classify_bank_alert_intent, parse_bank_alert


def test_uba_html_table_style_debit_uses_transaction_amount_not_balances():
    body = """
    Account Name | CUSTOMER NAME
    Transaction Type | DEBIT ALERT
    Transaction Amount | 53.75
    Transaction Currency | NGN
    Account Number | 2XX..86X
    Transaction Narration | CARD MAINT. QTR2 2026
    Transaction Remarks | 130426052855001292425801
    Date and Time | 02-Dec-2026 03:18
    Available Balance | 3,311.12
    Cleared Balance | 3,311.12
    """
    row = parse_bank_alert(
        sender="UBA.Alert@ubagroup.com",
        subject="UBA DEBIT Transaction Notification",
        body=body,
        email_date="Wed, 02 Dec 2026 03:18:00 +0000",
    )
    assert row.amount == Decimal("53.75")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date == date(2026, 12, 2)


def test_opay_transfer_narrative_uses_transfer_amount_not_available_balance():
    body = """
    Your transfer of ₦3,500.00 is successful.
    Your available balance is ₦1,452.99.
    Transfer Details:
    Name: POS Transfer - CUSTOMER
    Bank: MONIE POINT
    Account Number: 0000000000
    Amount: ₦3,500.00
    Transaction No.: 261201020100000000000000
    Transaction Date: Dec 1st, 2026 19:38:23
    """
    row = parse_bank_alert(
        sender="OPay <no-reply@opay-nigeria.com>",
        subject="Transfer Successful",
        body=body,
        email_date="Tue, 01 Dec 2026 19:38:23 +0000",
    )
    assert row.amount == Decimal("3500.00")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date == date(2026, 12, 1)


def test_gtbank_credit_notice_uses_labelled_amount_and_value_date():
    body = """
    We wish to inform you that a CREDIT transaction occurred on your account with us.
    Description: 0210452720:Int.Pd:01-11-2026 to 30-11-2026
    Amount : NGN 0.14
    Value Date : 2026-11-30
    Remarks : Interest run
    Time of Transaction : 9:44:55 PM
    Current Balance : NGN 23.81
    Available Balance : NGN 23.81
    """
    assert classify_bank_alert_intent("Transaction Notification", body) == "transaction_alert"
    row = parse_bank_alert(
        sender="GeNS@gtbank.com",
        subject="Transaction Notification",
        body=body,
        email_date="Mon, 30 Nov 2026 21:44:55 +0000",
    )
    assert row.amount == Decimal("0.14")
    assert row.currency == "NGN"
    assert row.type == "income"
    assert row.date == date(2026, 11, 30)


def test_opay_discount_campaign_is_marketing_not_a_transaction():
    assert classify_bank_alert_intent(
        "Your next discount could be Waiting!",
        "Discover a discount on your next purchase.",
    ) == "marketing"
