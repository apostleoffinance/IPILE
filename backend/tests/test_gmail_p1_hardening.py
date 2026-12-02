"""P1 hardening tests for references, provider identity, privacy and metrics."""

from app.api.v1.gmail_reliability import _provider_performance
from app.models.imports import ImportJob
from app.services.email_imports import (
    extract_transaction_reference,
    identify_email_provider,
    safe_sender_label,
)


def test_provider_identification_uses_exact_trusted_domain_and_subdomains():
    assert identify_email_provider("OPay <no-reply@opay-nigeria.com>") == "opay"
    assert identify_email_provider("alerts@mail.ubagroup.com") == "uba"
    assert identify_email_provider("GeNS@gtbank.com") == "gtbank"
    assert identify_email_provider("attacker@fakegtbank.com") == "other"


def test_sender_label_does_not_expose_local_part_or_full_address():
    label = safe_sender_label("OPay <private-user@opay-nigeria.com>")
    assert label == "opay (opay-nigeria.com)"
    assert "private-user" not in label
    assert "@" not in label


def test_transaction_reference_variants_are_normalized():
    assert (
        extract_transaction_reference("Transaction No.: OPY2612010201345259196431")
        == "OPY2612010201345259196431"
    )
    assert extract_transaction_reference("Reference Number: 099MNP2412650ty") == "099MNP2412650TY"
    assert extract_transaction_reference("RRN: 123456789012") == "123456789012"
    assert extract_transaction_reference("No transaction reference is supplied") is None


def test_piggyvest_bracket_reference_is_provider_scoped():
    subject = "₦22.93 has been added to your Flex Wallet [CLDFN-INT-12-2026]"
    assert extract_transaction_reference(subject, "contact@piggyvest.com") == "CLDFN-INT-12-2026"
    assert extract_transaction_reference(subject, "unknown@example.com") is None


def test_provider_performance_reports_success_rate_without_counting_ignored_as_attempted():
    jobs = [
        ImportJob(status="pending_review", result={"institution": "opay"}),
        ImportJob(status="approved", result={"institution": "opay"}),
        ImportJob(status="rejected", result={"institution": "opay"}),
        ImportJob(status="ignored", result={"institution": "opay"}),
        ImportJob(status="rejected", result={"institution": "uba"}),
    ]
    metrics = _provider_performance(jobs)
    assert metrics["opay"] == {
        "successful": 2,
        "failed": 1,
        "ignored": 1,
        "attempted": 3,
        "success_rate_percent": 66.67,
    }
    assert metrics["uba"]["success_rate_percent"] == 0.0
