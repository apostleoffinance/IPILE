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
            """Your transfer of NGN 12,500.00 is successful.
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
        email_date="Tue, 1 Dec 2026 19:38:23 +0000",
    )

    assert row.amount == Decimal(expected_amount)
    assert row.currency == "NGN"
    assert row.type == expected_direction
    assert row.date.isoformat() == "2026-12-01"
