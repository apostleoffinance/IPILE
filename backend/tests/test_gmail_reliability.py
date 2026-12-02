from __future__ import annotations

import base64

from app.core.config import Settings
from app.models.gmail import GmailConnection
from app.models.household import Household
from app.models.imports import ImportJob
from tests.conftest import TestingSessionLocal, register


def _gmail_raw(
    message_id: str,
    sender: str,
    subject: str,
    body: str,
    domain: str,
    internal_date: str = "1768584403000",
) -> dict:
    encoded = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    return {
        "id": message_id,
        "internalDate": internal_date,
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": sender},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": "Fri, 16 Jan 2026 16:26:43 +0000"},
                {
                    "name": "Authentication-Results",
                    "value": f"mx.google.com; dmarc=pass header.from={domain}",
                },
            ],
            "body": {"data": encoded},
        },
    }


def test_supported_provider_domains_are_searched_and_allowlisted():
    domains = Settings(gmail_allowed_sender_domains="custom.example").gmail_sender_domain_list
    required = {
        "opay-nigeria.com", "ubagroup.com", "gtbank.com",
        "zenithbank.com", "accessbankplc.com", "piggyvest.com",
        "custom.example",
    }
    assert required <= set(domains)


def test_zenith_and_access_alerts_flow_through_gmail_sync_to_review_queue(client, monkeypatch):
    from app.api.v1 import gmail as gmail_api

    register(client, "gmail-provider-e2e@example.com")
    with TestingSessionLocal() as db:
        household = db.query(Household).one()
        db.add(GmailConnection(
            household_id=household.id, enabled=True, email_address="provider-e2e@gmail.com",
            refresh_token_encrypted="encrypted-placeholder",
        ))
        db.commit()

    messages = {
        "zenith-debit-001": _gmail_raw(
            "zenith-debit-001", "EbusinessGroup <ebusinessgroup@zenithbank.com>",
            "ZENITH BANK TRANSACTION ALERT[DEBIT:NGN53.75]",
            """
            Account Number | 226****549
            Date of Transaction | 16/01/2026
            Amount | 53.75
            Value Date | 16/01/2026
            Currency | NGN
            Description | Card maintenance fee
            Transaction Type | DEBIT
            Available Balance | 15.68
            Current Balance | 15.68
            """,
            "zenithbank.com",
        ),
        "access-credit-001": _gmail_raw(
            "access-credit-001", "no_reply@accessbankplc.com",
            "AccessAlert Transaction Alert [Credit: 30,000.00 NGN]",
            """
            Your account has been Credited
            NGN 30,000.00
            Transaction Summary
            A/C Number | 171******249
            Description | Transfer received
            Reference Number | 099MNP2412650ty
            Transaction Date | 05-May-2024
            Available Balance | 131,730.11
            """,
            "accessbankplc.com", "1714927080000",
        ),
    }
    settings = Settings(
        gmail_allowed_sender_domains=(
            "opay-nigeria.com,ubagroup.com,gtbank.com,piggyvest.com"
        )
    )
    monkeypatch.setattr(gmail_api, "get_settings", lambda: settings)
    monkeypatch.setattr(gmail_api, "decrypt_refresh_token", lambda _: "refresh")
    monkeypatch.setattr(gmail_api, "refresh_access_token", lambda _: "access")
    monkeypatch.setattr(
        gmail_api,
        "list_recent_messages",
        lambda *_: [{"id": key} for key in messages],
    )
    monkeypatch.setattr(gmail_api, "fetch_message", lambda _token, key: messages[key])

    response = client.post("/api/v1/imports/gmail/sync")
    assert response.status_code == 200, response.text
    assert response.json()["queued"] == 2
    assert response.json()["rejected"] == 0

    with TestingSessionLocal() as db:
        jobs = (
            db.query(ImportJob)
            .filter(
                ImportJob.source == "email",
                ImportJob.status == "pending_review",
            )
            .all()
        )
        rows = [job.result["rows"][0] for job in jobs]
        by_direction = {row["type"]: row for row in rows}
        assert by_direction["expense"]["amount"] == "53.75"
        assert by_direction["income"]["amount"] == "30000.00"
        assert all(row["currency"] == "NGN" for row in rows)


def test_rejected_gmail_alert_can_be_previewed_and_recovered_to_manual_review(client, monkeypatch):
    from app.api.v1 import gmail_reliability as reliability

    register(client, "gmail-reprocess@example.com")
    raw = _gmail_raw(
        "recoverable-zenith-001", "EbusinessGroup <ebusinessgroup@zenithbank.com>",
        "ZENITH BANK TRANSACTION ALERT[DEBIT:NGN53.75]",
        """
        Account Number | 226****549
        Date of Transaction | 16/01/2026
        Amount | 53.75
        Value Date | 16/01/2026
        Currency | NGN
        Description | Card maintenance fee
        Transaction Type | DEBIT
        Available Balance | 15.68
        """,
        "zenithbank.com",
    )
    with TestingSessionLocal() as db:
        household = db.query(Household).one()
        db.add(GmailConnection(
            household_id=household.id, enabled=True, email_address="recover@gmail.com",
            refresh_token_encrypted="encrypted-placeholder",
        ))
        db.add(ImportJob(
            household_id=household.id, source="email", filename="Zenith debit",
            status="rejected", error_count=1,
            result={
                "provider": "gmail", "message_id": "recoverable-zenith-001",
                "sender": "EbusinessGroup <ebusinessgroup@zenithbank.com>",
                "rejection": {
                    "category": "amount_not_found",
                    "reason": "Previous parser did not recognise this template.",
                },
            },
        ))
        db.commit()

    settings = Settings(gmail_allowed_sender_domains="opay-nigeria.com,ubagroup.com,gtbank.com")
    monkeypatch.setattr(reliability, "get_settings", lambda: settings)
    monkeypatch.setattr(reliability, "decrypt_refresh_token", lambda _: "refresh")
    monkeypatch.setattr(reliability, "refresh_access_token", lambda _: "access")
    monkeypatch.setattr(reliability, "fetch_message", lambda _token, _message_id: raw)

    preview = client.post("/api/v1/imports/gmail/reprocess/preview", json={"limit": 10})
    assert preview.status_code == 200, preview.text
    assert preview.json()["dry_run"] is True
    assert preview.json()["outcomes"]["recoverable"] == 1
    assert preview.json()["items"][0]["amount"] == "53.75"

    blocked = client.post("/api/v1/imports/gmail/reprocess", json={"limit": 10})
    assert blocked.status_code == 400

    applied = client.post("/api/v1/imports/gmail/reprocess", json={"limit": 10, "confirm": True})
    assert applied.status_code == 200, applied.text
    assert applied.json()["recovered"] == 1
    with TestingSessionLocal() as db:
        job = db.query(ImportJob).filter(ImportJob.source == "email").one()
        assert job.status == "pending_review"
        assert job.result["rows"][0]["amount"] == "53.75"
        assert "body" not in job.result
        assert job.result["reprocessing"]["outcome"] == "recovered"


def test_gmail_diagnostics_explain_rejections_by_category(client):
    from app.api.v1.gmail_reliability import gmail_diagnostics

    register(client, "gmail-diagnostics@example.com")
    with TestingSessionLocal() as db:
        household = db.query(Household).one()
        db.add(ImportJob(
            household_id=household.id, source="email", filename="Unsupported alert",
            status="rejected", error_count=1,
            result={
                "provider": "gmail", "message_id": "diagnostic-message",
                "sender": "alerts@gtbank.com",
                "rejection": {
                    "category": "unsupported_format",
                    "reason": "No transaction amount found.",
                },
            },
        ))
        db.commit()
        result = gmail_diagnostics(
            ctx=type("Context", (), {"household": household})(), db=db
        )
    assert result["totals"]["rejected"] == 1
    assert result["totals"]["recoverable_rejected"] == 1
    assert result["rejections_by_category"]["unsupported_format"] == 1
    assert result["messages_by_sender_domain"]["gtbank.com"] == 1


def test_piggyvest_recovery_is_duplicate_safe_and_always_manual_review(
    client, monkeypatch
):
    from app.api.v1 import gmail_reliability as reliability
    from app.core.config import Settings
    from app.models.transaction import Transaction

    register(client, "gmail-piggyvest-recovery@example.com")
    subject = (
        "Olaoluwa, ₦2.37 has been added to your Flex Wallet "
        "[CLDFN-INT-PB-12-2026]"
    )
    raw = _gmail_raw(
        "piggyvest-recovery-001",
        "PiggyVest <contact@piggyvest.com>",
        subject,
        "Transaction Date: 01-Dec-2026 14:05",
        "piggyvest.com",
        "1796133900000",
    )
    with TestingSessionLocal() as db:
        household = db.query(Household).one()
        db.add(GmailConnection(
            household_id=household.id,
            enabled=True,
            email_address="recovery@gmail.com",
            refresh_token_encrypted="encrypted-placeholder",
        ))
        for message_id in ("piggyvest-recovery-001", "piggyvest-recovery-duplicate"):
            db.add(ImportJob(
                household_id=household.id,
                source="email",
                filename=subject,
                status="rejected",
                error_count=1,
                result={
                    "provider": "gmail",
                    "message_id": message_id,
                    "sender": "PiggyVest <contact@piggyvest.com>",
                    "subject": subject,
                    "rejection": {
                        "category": "amount",
                        "reason": "Previous parser did not recognise this subject amount.",
                    },
                },
            ))
        db.commit()

    settings = Settings(gmail_allowed_sender_domains="piggyvest.com")
    monkeypatch.setattr(reliability, "get_settings", lambda: settings)
    monkeypatch.setattr(reliability, "decrypt_refresh_token", lambda _: "refresh")
    monkeypatch.setattr(reliability, "refresh_access_token", lambda _: "access")
    monkeypatch.setattr(
        reliability,
        "fetch_message",
        lambda _token, message_id: {
            **raw,
            "id": message_id,
        },
    )

    preview = client.post(
        "/api/v1/imports/gmail/reprocess/preview",
        json={"limit": 10},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["dry_run"] is True
    assert preview.json()["outcomes"]["recoverable"] == 2
    assert all(item["amount"] == "2.37" for item in preview.json()["items"])

    with TestingSessionLocal() as db:
        assert db.query(ImportJob).filter(
            ImportJob.source == "email",
            ImportJob.status == "rejected",
        ).count() == 2
        assert db.query(Transaction).count() == 0

    applied = client.post(
        "/api/v1/imports/gmail/reprocess",
        json={"limit": 10, "confirm": True},
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["recovered"] == 1
    assert applied.json()["duplicates"] == 1

    with TestingSessionLocal() as db:
        jobs = db.query(ImportJob).filter(ImportJob.source == "email").all()
        assert sorted(job.status for job in jobs) == ["ignored", "pending_review"]
        recovered = next(job for job in jobs if job.status == "pending_review")
        assert recovered.result["rows"][0]["amount"] == "2.37"
        assert recovered.result["rows"][0]["currency"] == "NGN"
        assert recovered.result["rows"][0]["type"] == "income"
        assert recovered.result["rows"][0]["external_id"] == (
            "bankref:piggyvest.com:CLDFN-INT-PB-12-2026"
        )
        assert recovered.result["reprocessing"]["outcome"] == "recovered"
        assert "body" not in recovered.result
        assert db.query(Transaction).count() == 0
