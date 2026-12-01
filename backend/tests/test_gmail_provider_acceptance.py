"""Provider-level Gmail acceptance tests using sanitised fixture-shaped messages."""

from __future__ import annotations

import base64
import json
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app.services.email_imports import classify_bank_alert_intent, parse_bank_alert
from tests.conftest import register

_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "gmail_provider_acceptance.json"


def _fixtures() -> list[dict]:
    return json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))["messages"]


def _gmail_message(fixture: dict) -> dict:
    body = fixture["body"]
    encoded = base64.urlsafe_b64encode(body.encode("utf-8")).decode("ascii").rstrip("=")
    return {
        "id": fixture["id"],
        "internalDate": "1796130000000",
        "payload": {
            "mimeType": fixture["content_type"],
            "headers": [
                {"name": "From", "value": fixture["sender"]},
                {"name": "Subject", "value": fixture["subject"]},
                {"name": "Date", "value": "Tue, 1 Dec 2026 10:00:00 +0000"},
                {
                    "name": "Authentication-Results",
                    "value": (
                        "mx.google.com; dmarc=pass header.from="
                        + fixture["sender"].split("@", 1)[1].split(">", 1)[0]
                    ),
                },
            ],
            "body": {"data": encoded},
        },
    }


def test_provider_fixture_matrix_classifies_and_extracts_expected_values() -> None:
    from app.services.gmail import extract_message

    for fixture in _fixtures():
        extracted = extract_message(_gmail_message(fixture))
        body = extracted["body"]
        if fixture["kind"] == "ignored":
            assert classify_bank_alert_intent(
                fixture["subject"], body
            ) == fixture["expected"]["intent"], fixture["id"]
            continue

        assert classify_bank_alert_intent(
            fixture["subject"], body
        ) == "transaction_alert", fixture["id"]
        row = parse_bank_alert(
            sender=fixture["sender"],
            subject=fixture["subject"],
            body=body,
            email_date=extracted["date"],
            message_id=fixture["id"],
        )
        expected = fixture["expected"]
        assert row.amount == Decimal(expected["amount"]), fixture["id"]
        assert row.currency == expected["currency"], fixture["id"]
        assert row.type == expected["direction"], fixture["id"]
        assert row.date.isoformat() == expected["date"], fixture["id"]


def test_provider_fixtures_flow_through_gmail_sync_into_review_queue(
    client: TestClient, monkeypatch
) -> None:
    from app.api.v1 import gmail as gmail_api
    from app.core.config import Settings
    from app.models.gmail import GmailConnection
    from app.models.household import Household
    from app.models.imports import ImportJob
    from tests.conftest import TestingSessionLocal

    register(client, "gmail-provider-acceptance@example.com")
    with TestingSessionLocal() as db:
        household = db.query(Household).one()
        db.add(
            GmailConnection(
                household_id=household.id,
                enabled=True,
                email_address="provider-fixtures@gmail.com",
                refresh_token_encrypted="encrypted-placeholder",
            )
        )
        db.commit()

    fixtures = _fixtures()
    raw_by_id = {fixture["id"]: _gmail_message(fixture) for fixture in fixtures}
    domains = "opay-nigeria.com,ubagroup.com,gtbank.com,piggyvest.com"
    monkeypatch.setattr(
        gmail_api, "get_settings", lambda: Settings(gmail_allowed_sender_domains=domains)
    )
    monkeypatch.setattr(gmail_api, "decrypt_refresh_token", lambda _value: "refresh-token")
    monkeypatch.setattr(gmail_api, "refresh_access_token", lambda _value: "access-token")
    monkeypatch.setattr(
        gmail_api,
        "list_recent_messages",
        lambda *_args: [{"id": fixture["id"]} for fixture in fixtures],
    )
    monkeypatch.setattr(
        gmail_api, "fetch_message", lambda _token, message_id: raw_by_id[message_id]
    )

    response = client.post("/api/v1/imports/gmail/sync")
    assert response.status_code == 200, response.text
    summary = response.json()
    assert summary["scanned"] == len(fixtures)
    assert summary["queued"] == 7
    assert summary["ignored"] == 2
    assert summary["rejected"] == 0
    assert summary["pending_review_total"] == 7

    with TestingSessionLocal() as db:
        household = db.query(Household).one()
        jobs = (
            db.query(ImportJob)
            .filter(
                ImportJob.household_id == household.id,
                ImportJob.source == "email",
            )
            .all()
        )
        queued = [job for job in jobs if job.status == "pending_review"]
        ignored = [job for job in jobs if job.status == "ignored"]
        assert len(queued) == 7
        assert len(ignored) == 2
        rows_by_subject = {
            job.filename: job.result["rows"][0]
            for job in queued
        }
        for fixture in fixtures:
            if fixture["kind"] != "transaction":
                continue
            row = rows_by_subject[fixture["subject"]]
            assert row["amount"] == fixture["expected"]["amount"]
            assert row["currency"] == fixture["expected"]["currency"]
            assert row["type"] == fixture["expected"]["direction"]
            assert row["date"] == fixture["expected"]["date"]
        assert {job.result["intent"] for job in ignored} == {"marketing", "statement"}
