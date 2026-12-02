from datetime import date
from decimal import Decimal

import pytest

from app.services.email_imports import identify_email_provider, parse_bank_alert
from app.services.provider_compatibility import compatibility_dashboard


@pytest.mark.parametrize(
    ("sender", "provider"),
    [
        ("alerts@opay-nigeria.com", "opay"),
        ("UBA.Alert@ubagroup.com", "uba"),
        ("GeNS <noreply@gtbank.com>", "gtbank"),
        ("alerts@zenithbank.com", "zenith"),
        ("alerts@accessbankplc.com", "access_bank"),
        ("alerts@firstbanknigeria.com", "first_bank"),
        ("alerts@fidelitybank.ng", "fidelity_bank"),
        ("alerts@fcmb.com", "fcmb"),
        ("alerts@stanbicibtc.com", "stanbic_ibtc"),
        ("alerts@sterling.ng", "sterling"),
        ("alerts@wemabank.com", "wema"),
        ("alerts@unionbankng.com", "union_bank"),
        ("alerts@moniepoint.com", "moniepoint"),
        ("alerts@kuda.com", "kuda"),
        ("alerts@piggyvest.com", "piggyvest"),
    ],
)
def test_provider_registry_uses_exact_or_subdomain_matches(sender: str, provider: str) -> None:
    assert identify_email_provider(sender) == provider


def test_provider_registry_does_not_match_lookalike_domains() -> None:
    assert identify_email_provider("alerts@notgtbank.com") == "other"
    assert identify_email_provider("alerts@gtbank.com.attacker.example") == "other"


def test_compatibility_dashboard_distinguishes_validation_from_registration() -> None:
    dashboard = compatibility_dashboard()
    summary = dashboard["summary"]
    assert summary == {
        "supported": 3,
        "partial": 1,
        "unsupported": 11,
        "total_registered": 15,
    }
    by_id = {item["id"]: item for item in dashboard["providers"]}
    assert by_id["uba"]["compatibility"] == "supported"
    assert by_id["gtbank"]["sample_count"] == 2
    assert by_id["piggyvest"]["compatibility"] == "partial"
    assert by_id["zenith"]["compatibility"] == "unsupported"
    assert dashboard["safety"]["unknown_or_ambiguous_fields"] == "manual_review"
    assert dashboard["safety"]["sender_domain_is_not_transaction_evidence"] is True


def test_generic_fallback_parses_explicit_transaction_fields_for_unregistered_sender() -> None:
    row = parse_bank_alert(
        sender="alerts@regionalbank.example",
        subject="Transaction notification",
        body=(
            "Transaction Type: DEBIT\n"
            "Amount: NGN 1,250.00\n"
            "Transaction Date: 2026-11-30"
        ),
        email_date=None,
    )
    assert row.amount == Decimal("1250.00")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date == date(2026, 11, 30)


@pytest.mark.parametrize(
    "body",
    [
        "Transaction Type: DEBIT\nTransaction Type: CREDIT\n"
        "Amount: NGN 1,250.00\nTransaction Date: 2026-11-30",
        "Transaction Type: DEBIT\nAmount: NGN 1,250.00\n"
        "Transaction Date: not-a-date",
    ],
)
def test_generic_fallback_fails_closed_when_direction_or_date_is_ambiguous(body: str) -> None:
    with pytest.raises(ValueError):
        parse_bank_alert(
            sender="alerts@regionalbank.example",
            subject="Transaction notification",
            body=body,
            email_date=None,
        )
