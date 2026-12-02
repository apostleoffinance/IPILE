"""Tests for provider-independent bank alert parsing and automation."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.services.email_imports import parse_bank_alert
from tests.conftest import register


def test_bank_alert_parser_recognizes_iso_codes_and_symbols() -> None:
    base = {
        "sender": "alerts@bank.example",
        "subject": "Credit Alert",
        "email_date": "Thu, 26 Nov 2026 09:00:00 +0100",
    }
    usd = parse_bank_alert(**base, body="You received USD 125.50. Ref: USD123456")
    eur = parse_bank_alert(**base, body="You received € 80.00. Ref: EUR123456")
    ambiguous = parse_bank_alert(**base, body="You received $ 80.00. Ref: USD123457")
    assert usd.currency == "USD"
    assert eur.currency == "EUR"
    assert ambiguous.currency is None
    assert usd.amount == Decimal("125.50")


def test_alert_preferences_default_to_review_and_can_be_changed(client: TestClient) -> None:
    register(client, "gmail-preferences@example.com")
    initial = client.get("/api/v1/imports/preferences")
    assert initial.status_code == 200
    assert initial.json()["automation_mode"] == "review_everything"
    saved = client.put(
        "/api/v1/imports/preferences",
        json={"automation_mode": "auto_trusted"},
    )
    assert saved.status_code == 200
    assert saved.json()["automation_mode"] == "auto_trusted"
    invalid = client.put(
        "/api/v1/imports/preferences",
        json={"automation_mode": "auto_everything_without_review"},
    )
    assert invalid.status_code == 422



def test_auto_trusted_posts_only_exact_bank_and_currency_match(
    client: TestClient, monkeypatch
) -> None:
    from app.api.v1 import imports as imports_api
    from app.core.config import Settings

    register(client, "automatic-alert@example.com")
    client.post(
        "/api/v1/accounts",
        json={
            "name": "GTBank Current",
            "type": "bank",
            "currency": "NGN",
            "institution": "GTBank",
            "current_balance": "5000.00",
        },
    ).json()
    saved = client.put(
        "/api/v1/imports/preferences",
        json={"automation_mode": "auto_trusted"},
    )
    assert saved.status_code == 200
    monkeypatch.setattr(
        imports_api,
        "get_settings",
        lambda: Settings(
            inbound_email_domain="imports.example.test",
            inbound_email_webhook_secret="test-secret",
        ),
    )
    mailbox = client.post("/api/v1/imports/mailbox").json()
    response = client.post(
        "/api/v1/imports/inbound-email",
        headers={"X-Inbound-Email-Secret": "test-secret"},
        json={
            "To": mailbox["address"],
            "From": "alerts@gtbank.com",
            "Subject": "Credit Alert",
            "TextBody": "Your account was credited NGN 1,000.00 on 26/11/2026. Ref: GTB123456",
            "MessageID": "gmail-like-delivery-001",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    transactions = client.get("/api/v1/transactions").json()
    assert len(transactions) == 1
    balance = Decimal(client.get("/api/v1/accounts").json()[0]["current_balance"])
    assert balance == Decimal("6000.00")



def test_gmail_oauth_flow_encrypts_refresh_token_and_consumes_state(
    client: TestClient, monkeypatch
) -> None:
    from urllib.parse import parse_qs, urlsplit

    from cryptography.fernet import Fernet

    from app.api.v1 import gmail as gmail_api
    from app.core.config import Settings
    from app.models.gmail import GmailConnection
    from app.services import gmail as gmail_service
    from tests.conftest import TestingSessionLocal

    register(client, "gmail-oauth@example.com")
    settings = Settings(
        gmail_oauth_client_id="google-client",
        gmail_oauth_client_secret="google-secret",
        gmail_oauth_redirect_uri="https://api.ipile.app/api/v1/imports/gmail/callback",
        gmail_sync_secret="sync-secret",
        gmail_token_encryption_key=Fernet.generate_key().decode("ascii"),
        gmail_allowed_sender_domains="bank.example",
        cors_origins="https://ipile.app",
    )
    monkeypatch.setattr(gmail_api, "get_settings", lambda: settings)
    monkeypatch.setattr(gmail_service, "get_settings", lambda: settings)

    started = client.post("/api/v1/imports/gmail/connect")
    assert started.status_code == 200, started.text
    authorization = started.json()["authorization_url"]
    query = parse_qs(urlsplit(authorization).query)
    assert query["scope"] == [gmail_service.GMAIL_SCOPE]
    assert query["access_type"] == ["offline"]
    state = query["state"][0]

    monkeypatch.setattr(
        gmail_api,
        "exchange_code",
        lambda _code: {"access_token": "access-token", "refresh_token": "refresh-token"},
    )
    monkeypatch.setattr(
        gmail_api,
        "gmail_get",
        lambda _token, _path: {"emailAddress": "bank-alerts@gmail.com"},
    )
    callback = client.get(
        "/api/v1/imports/gmail/callback",
        params={"code": "one-time-code", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 303
    assert "gmail=connected" in callback.headers["location"]

    with TestingSessionLocal() as db:
        connection = db.query(GmailConnection).one()
        assert connection.enabled is True
        assert connection.email_address == "bank-alerts@gmail.com"
        assert connection.refresh_token_encrypted != "refresh-token"
        assert connection.state_hash is None

    replay = client.get(
        "/api/v1/imports/gmail/callback",
        params={"code": "one-time-code", "state": state},
        follow_redirects=False,
    )
    assert "gmail=expired" in replay.headers["location"]



def test_gmail_search_is_restricted_to_allowlisted_sender_domains(monkeypatch) -> None:
    from app.services import gmail as gmail_service

    captured: list[dict] = []

    def fake_gmail_get(_token: str, _path: str, params: dict | None = None) -> dict:
        captured.append(params or {})
        return {"messages": []}

    monkeypatch.setattr(gmail_service, "gmail_get", fake_gmail_get)
    assert gmail_service.list_recent_messages("access-token", None, []) == []
    assert captured == []
    gmail_service.list_recent_messages(
        "access-token",
        None,
        ["gtbank.com", "kuda.com"],
    )
    assert "from:gtbank.com" in captured[0]["q"]
    assert "from:kuda.com" in captured[0]["q"]



def test_gmail_sender_authentication_requires_aligned_dmarc() -> None:
    from app.api.v1.gmail import _gmail_dmarc_passes_for_sender

    passed = "mx.google.com; dmarc=pass header.from=gtbank.com"
    mismatched = "mx.google.com; dmarc=pass header.from=attacker.example"
    failed = "mx.google.com; dmarc=fail header.from=gtbank.com"
    assert _gmail_dmarc_passes_for_sender("GTBank <alerts@gtbank.com>", passed)
    assert not _gmail_dmarc_passes_for_sender("alerts@gtbank.com", mismatched)
    assert not _gmail_dmarc_passes_for_sender("alerts@gtbank.com", failed)



def test_provider_neutral_intelligence_enriches_forwarded_alert_review(
    client: TestClient, monkeypatch
) -> None:
    from app.api.v1 import imports as imports_api
    from app.core.config import Settings

    register(client, "intelligence-review@example.com")
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "OPay Wallet",
            "type": "bank",
            "currency": "NGN",
            "institution": "OPay",
            "current_balance": "25000.00",
        },
    ).json()
    monkeypatch.setattr(
        imports_api,
        "get_settings",
        lambda: Settings(
            inbound_email_domain="imports.example.test",
            inbound_email_webhook_secret="test-secret",
        ),
    )
    mailbox = client.post("/api/v1/imports/mailbox").json()
    response = client.post(
        "/api/v1/imports/inbound-email",
        headers={"X-Inbound-Email-Secret": "test-secret"},
        json={
            "To": mailbox["address"],
            "From": "no-reply@opayweb.com",
            "Subject": "Debit Alert",
            "TextBody": (
                "Your wallet was debited NGN 2,500.00 for fuel on "
                "26/11/2026. Ref: OPY123456"
            ),
            "MessageID": "forwarding-event-001",
        },
    )
    assert response.status_code == 200, response.text
    queue = client.get("/api/v1/imports/review")
    assert queue.status_code == 200
    item = queue.json()[0]
    assert item["result"]["account_match"] == "exact_institution"
    assert item["result"]["suggested_account_id"] == account["id"]
    intelligence = item["result"]["intelligence"]
    assert intelligence["normalized_event"]["provider"] == "cloudflare_forwarding"
    assert intelligence["normalized_event"]["external_id"].startswith("bankref:opayweb.com:")
    assert intelligence["sender_verified"] is True
    assert intelligence["confidence_band"] == "high"
    assert "category_name" in item["result"]["rows"][0]


def test_same_bank_event_has_same_identity_across_ingestion_providers() -> None:
    forwarded = parse_bank_alert(
        sender="alerts@gtbank.com",
        subject="Debit Alert",
        body="Your account was debited NGN 5,000.00 on 26/11/2026. Ref: CROSS12345",
        email_date="Thu, 26 Nov 2026 09:00:00 +0100",
        message_id="cloudflare-message-id",
    )
    gmail = parse_bank_alert(
        sender="alerts@gtbank.com",
        subject="Debit Alert",
        body="Your account was debited NGN 5,000.00 on 26/11/2026. Ref: CROSS12345",
        email_date="Thu, 26 Nov 2026 09:00:00 +0100",
        message_id="gmail-message-id",
    )
    assert forwarded.external_id == gmail.external_id


def test_gmail_extracts_html_only_bank_alerts_without_script_noise() -> None:
    import base64

    from app.services.gmail import extract_message

    html_body = """
    <html><head><style>.amount { color: red; }</style></head>
    <body>
      <p>Debit Alert</p>
      <p>Your account was debited NGN 5,000.00 on 26/11/2026.</p>
      <p>Ref: GTB123456</p>
      <script>NGN 999,999.00</script>
    </body></html>
    """
    encoded = base64.urlsafe_b64encode(html_body.encode()).decode().rstrip("=")
    message = extract_message({
        "id": "gmail-html-message",
        "payload": {
            "mimeType": "text/html",
            "headers": [
                {"name": "From", "value": "GTBank <alerts@gtbank.com>"},
                {"name": "Subject", "value": "Debit Alert"},
                {"name": "Date", "value": "Thu, 26 Nov 2026 09:00:00 +0100"},
            ],
            "body": {"data": encoded},
        },
    })

    assert "NGN 5,000.00" in message["body"]
    assert "999,999.00" not in message["body"]
    row = parse_bank_alert(
        sender=message["from"],
        subject=message["subject"],
        body=message["body"],
        email_date=message["date"],
        message_id=message["message_id"],
    )
    assert row.amount == Decimal("5000.00")
    assert row.currency == "NGN"


def test_gmail_prefers_plain_text_when_multipart_alternative_contains_both() -> None:
    import base64

    from app.services.gmail import extract_message

    def encoded(value: str) -> str:
        return base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")

    message = extract_message({
        "id": "gmail-multipart-message",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [{"name": "From", "value": "alerts@gtbank.com"}],
            "parts": [
                {"mimeType": "text/plain", "body": {"data": encoded("Debit NGN 5,000.00")}},
                {"mimeType": "text/html", "body": {"data": encoded("<p>Debit NGN 5,000.00</p>")}},
            ],
        },
    })

    assert message["body"] == "Debit NGN 5,000.00"



def test_gmail_oauth_callback_logs_failure_stage_without_exception_details(
    client: TestClient, monkeypatch, caplog
) -> None:
    import logging
    from urllib.parse import parse_qs, urlsplit

    from cryptography.fernet import Fernet

    from app.api.v1 import gmail as gmail_api
    from app.core.config import Settings
    from app.services import gmail as gmail_service

    register(client, "gmail-oauth-failure@example.com")
    settings = Settings(
        gmail_oauth_client_id="google-client",
        gmail_oauth_client_secret="google-secret",
        gmail_oauth_redirect_uri="https://api.ipile.app/api/v1/imports/gmail/callback",
        gmail_sync_secret="sync-secret",
        gmail_token_encryption_key=Fernet.generate_key().decode("ascii"),
        gmail_allowed_sender_domains="bank.example",
        cors_origins="https://ipile.app",
    )
    monkeypatch.setattr(gmail_api, "get_settings", lambda: settings)
    monkeypatch.setattr(gmail_service, "get_settings", lambda: settings)

    started = client.post("/api/v1/imports/gmail/connect")
    query = parse_qs(urlsplit(started.json()["authorization_url"]).query)
    state = query["state"][0]

    def fail_exchange(_code: str) -> dict:
        raise RuntimeError("must-not-appear-in-logs")

    monkeypatch.setattr(gmail_api, "exchange_code", fail_exchange)
    with caplog.at_level(logging.ERROR, logger="app.api.v1.gmail"):
        callback = client.get(
            "/api/v1/imports/gmail/callback",
            params={"code": "sensitive-one-time-code", "state": state},
            follow_redirects=False,
        )

    assert callback.status_code == 303
    assert "gmail=error" in callback.headers["location"]
    assert "stage=token_exchange" in caplog.text
    assert "exception_type=RuntimeError" in caplog.text
    assert "must-not-appear-in-logs" not in caplog.text
    assert "sensitive-one-time-code" not in caplog.text


def test_oauth_callback_access_log_redacts_query_string() -> None:
    import logging

    from app.main import OAuthCallbackQueryRedactionFilter

    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %s',
        (
            "127.0.0.1",
            "GET",
            "/api/v1/imports/gmail/callback?code=secret&state=private",
            "1.1",
            303,
        ),
        None,
    )

    assert OAuthCallbackQueryRedactionFilter().filter(record)
    assert record.args[2] == "/api/v1/imports/gmail/callback"
    assert "secret" not in str(record.args)
    assert "private" not in str(record.args)


def test_shared_date_parser_supports_bank_alert_datetime_variants() -> None:
    from app.services.import_adapters import _parse_date

    assert _parse_date("01-Dec-2026 10:13").isoformat() == "2026-12-01"
    assert _parse_date("Dec 1, 2026 12:55:52").isoformat() == "2026-12-01"
    assert _parse_date("Dec 1, 2026 12:55").isoformat() == "2026-12-01"
    assert _parse_date("01-Dec-2026 10:13:45").isoformat() == "2026-12-01"


def test_uba_html_table_alert_with_transaction_and_balance_amounts() -> None:
    from app.services.email_imports import parse_bank_alert

    row = parse_bank_alert(
        sender="UBA Alerts <alerts@ubagroup.com>",
        subject="Transaction Alert",
        body=(
            "Transaction Type DEBIT ALERT Transaction Amount 36,281.56 "
            "Transaction Currency NGN Transaction Narration Web Pur RENDER.COM "
            "Transaction Remarks 120153132107 / 000000172703 "
            "Date and Time 01-Dec-2026 10:13 Available Balance 3,414.87 "
            "Cleared Balance 3,414.87"
        ),
        email_date="Tue, 1 Dec 2026 10:13:00 +0100",
    )
    assert row.amount == Decimal("36281.56")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date.isoformat() == "2026-12-01"


def test_uba_authoritative_transaction_type_wins_over_incidental_direction_words() -> None:
    row = parse_bank_alert(
        sender="UBA.Alert@ubagroup.com",
        subject="UBA DEBIT Transaction Notification",
        body=(
            "Transaction Type: DEBIT ALERT\n"
            "Transaction Amount: 53.75\n"
            "Transaction Currency: NGN\n"
            "Transaction Narration: transfer to merchant; prior credit adjustment\n"
            "Date and Time: 02-Dec-2026 03:18\n"
            "Available Balance: 3,311.12\n"
            "Cleared Balance: 3,311.12"
        ),
        email_date="Wed, 2 Dec 2026 03:18:00 +0100",
    )
    assert row.type == "expense"


def test_opay_transfer_confirmation_with_available_balance() -> None:
    from app.services.email_imports import parse_bank_alert

    row = parse_bank_alert(
        sender="OPay <no-reply@opay-nigeria.com>",
        subject="Transfer successful",
        body=(
            "Your transfer of ₦5,100.00 is successful. Your available balance is "
            "₦45,712.99. Transfer Details: Name POS Transfer-BLESSING "
            "Bank MONIE POINT Amount ₦5,100.00 Transaction No. 261201020100326228267126 "
            "Transaction Date: Dec 1st, 2026 12:55:52"
        ),
        email_date="Tue, 1 Dec 2026 12:56:00 +0100",
    )
    assert row.amount == Decimal("5100.00")
    assert row.currency == "NGN"
    assert row.type == "expense"
    assert row.date.isoformat() == "2026-12-01"


def test_rejection_reason_has_stable_failure_category() -> None:
    from app.services.email_imports import classify_bank_alert_rejection

    assert classify_bank_alert_rejection("Bank alert date is missing.") == "date"
    assert (
        classify_bank_alert_rejection("Could not determine debit or credit.")
        == "transaction_direction"
    )
    assert (
        classify_bank_alert_rejection("Sender authentication did not pass DMARC.")
        == "sender_authentication"
    )


def test_provider_neutral_parser_handles_unseen_institution_and_multiple_currencies() -> None:
    samples = [
        (
            "alerts@northstar-finance.example",
            "Payment notification",
            "Your card payment of GBP 42.80 was successful on 2026-11-28. Ref: NS123456",
            "GBP",
            "expense",
            "42.80",
        ),
        (
            "notify@river-wallet.example",
            "Money received",
            "You received KES 12,500.00 on 28 Nov 2026. Reference: RW123456",
            "KES",
            "income",
            "12500.00",
        ),
        (
            "mail@contoso-payments.example",
            "Outgoing transfer completed",
            "Outgoing transfer amount: SGD 88.20; Transaction Date: 2026-11-29; Status: completed",
            "SGD",
            "expense",
            "88.20",
        ),
    ]
    for sender, subject, body, currency, direction, amount in samples:
        row = parse_bank_alert(
            sender=sender,
            subject=subject,
            body=body,
            email_date="Sun, 29 Nov 2026 10:00:00 +0000",
        )
        assert row.currency == currency
        assert row.type == direction
        assert row.amount == Decimal(amount)
        assert row.extraction_confidence is not None


def test_provider_neutral_parser_ignores_balance_after_transaction_amount() -> None:
    row = parse_bank_alert(
        sender="alerts@unlisted-institution.example",
        subject="Payment confirmation",
        body=(
            "Your payment of USD 25.00 was successful. "
            "Available balance USD 975.00. Date: 2026-11-29."
        ),
        email_date="Sun, 29 Nov 2026 10:00:00 +0000",
    )
    assert row.amount == Decimal("25.00")
    assert row.currency == "USD"
    assert row.type == "expense"


def test_provider_neutral_parser_rejects_conflicting_direction_and_multiple_amounts() -> None:
    with pytest.raises(ValueError, match="conflicting debit and credit"):
        parse_bank_alert(
            sender="alerts@unlisted-institution.example",
            subject="Transaction update",
            body=(
                "Your account was debited USD 20.00 and then credited USD 20.00 "
                "on 2026-11-29."
            ),
            email_date="Sun, 29 Nov 2026 10:00:00 +0000",
        )

    with pytest.raises(ValueError, match="exactly one unambiguous"):
        parse_bank_alert(
            sender="alerts@unlisted-institution.example",
            subject="Activity notification",
            body=(
                "Two payments were made: USD 20.00 and USD 30.00 "
                "on 2026-11-29."
            ),
            email_date="Sun, 29 Nov 2026 10:00:00 +0000",
        )

def test_parser_excludes_available_amount_and_rejects_multiple_transaction_amounts() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Debit Alert",
        body=(
            "Your account was debited NGN 500.00. "
            "Available Amount: NGN 9000.00 on 2026-11-30."
        ),
        email_date="Mon, 30 Nov 2026 10:00:00 +0000",
    )
    assert row.amount == Decimal("500.00")
    assert row.currency == "NGN"
    assert row.type == "expense"

    with pytest.raises(ValueError, match="exactly one unambiguous"):
        parse_bank_alert(
            sender="alerts@bank.example",
            subject="Transaction Alert",
            body=(
                "Transaction Amount NGN 100.00. "
                "Transaction Amount NGN 200.00 on 2026-11-30."
            ),
            email_date="Mon, 30 Nov 2026 10:00:00 +0000",
        )


def test_parser_rejects_conflicting_transaction_currency_indicators() -> None:
    with pytest.raises(ValueError, match="conflicting transaction currency"):
        parse_bank_alert(
            sender="alerts@bank.example",
            subject="Transaction Alert",
            body=(
                "Transaction Amount 100.00. Transaction Currency NGN. "
                "Transaction Currency USD. Date: 2026-11-30."
            ),
            email_date="Mon, 30 Nov 2026 10:00:00 +0000",
        )

    with pytest.raises(ValueError, match="conflicts with transaction currency field"):
        parse_bank_alert(
            sender="alerts@bank.example",
            subject="Transaction Alert",
            body=(
                "Transaction Amount USD 100.00. Transaction Currency NGN. "
                "Date: 2026-11-30."
            ),
            email_date="Mon, 30 Nov 2026 10:00:00 +0000",
        )


def test_parser_does_not_borrow_currency_from_balance() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Debit Alert",
        body=(
            "Available balance NGN 500.00. "
            "Transaction Amount USD 10.00 on 2026-11-30."
        ),
        email_date="Mon, 30 Nov 2026 10:00:00 +0000",
    )
    assert row.amount == Decimal("10.00")
    assert row.currency == "USD"


def test_parser_prioritizes_explicit_credit_over_purchase_narration() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Credit Alert",
        body=(
            "Your account was credited NGN 100.00 on 2026-11-30. "
            "Narration: purchase refund."
        ),
        email_date="Mon, 30 Nov 2026 10:00:00 +0000",
    )
    assert row.type == "income"


def test_parser_rejects_invalid_transaction_date_even_when_email_date_is_valid() -> None:
    with pytest.raises(ValueError, match="transaction date is invalid"):
        parse_bank_alert(
            sender="alerts@bank.example",
            subject="Debit Alert",
            body="Your account was debited NGN 125.50 on 31/02/2026.",
            email_date="Tue, 1 Dec 2026 10:00:00 +0000",
        )

def test_reference_currency_prefix_is_not_parsed_as_an_amount() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Credit Alert",
        body="You received USD 125.50 on 26/11/2026. Ref: USD123456",
    )
    assert row.amount == Decimal("125.50")
    assert row.currency == "USD"


def test_gmail_intent_classifier_separates_transaction_alerts_from_other_mail() -> None:
    from app.services.email_imports import classify_bank_alert_intent

    cases = [
        ("Transfer Successful", "Your transfer of ₦5,100.00 is successful.", "transaction_alert"),
        (
            "UBA DEBIT Transaction Notification",
            "Transaction Amount NGN 100.00",
            "transaction_alert",
        ),
        (
            "UBA CREDIT Transaction Notification",
            "Transaction Amount NGN 100.00",
            "transaction_alert",
        ),
        ("Transaction Notification", "Your account was debited NGN 100.00", "transaction_alert"),
        ("Olaoluwa, ₦2.37 has been added to your Flex Wallet", "Flex Wallet", "transaction_alert"),
        ("Monthly Statement for NOVEMBER 2026", "Your account statement is ready", "statement"),
        ("Statement for OPay Account", "Download your statement", "statement"),
        ("Secure Your Account", "Protect your account today", "account_notification"),
        ("INACTIVE ACCOUNT NOTICE", "Your account is inactive", "account_notification"),
        ("Today's FX Rate for Naira Card Transactions", "Today's exchange rates", "marketing"),
        ("Register for the Zenith SME Learning Series", "Join our event", "marketing"),
        ("Checked Your Cashback Lately?", "See your cashback offers", "marketing"),
        ("Financial update", "Please review this information", "unknown_financial"),
    ]
    for subject, body, expected in cases:
        assert classify_bank_alert_intent(subject, body) == expected




def test_amount_extraction_prioritizes_transaction_field_over_fee_and_rewards() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Debit Alert",
        body=(
            "Transaction Amount NGN 12,500.00\n"
            "Transaction Currency NGN\n"
            "Transaction Fee NGN 50.00\n"
            "Cashback Reward NGN 250.00\n"
            "Available Balance NGN 87,450.00"
        ),
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert row.amount == Decimal("12500.00")
    assert row.currency == "NGN"


def test_amount_extraction_prefers_explicit_field_to_other_currency_values() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Payment confirmation",
        body=(
            "Payment of USD 25.00 completed.\n"
            "Service fee USD 1.00.\n"
            "New wallet balance USD 974.00."
        ),
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert row.amount == Decimal("25.00")
    assert row.currency == "USD"


def test_amount_extraction_rejects_distinct_explicit_transaction_amounts() -> None:
    with pytest.raises(ValueError, match="exactly one unambiguous"):
        parse_bank_alert(
            sender="alerts@bank.example",
            subject="Transaction Alert",
            body=(
                "Transaction Amount NGN 100.00\n"
                "Transaction Amount NGN 200.00"
            ),
            email_date="Tue, 1 Dec 2026 10:00:00 +0100",
        )


def test_html_extraction_preserves_table_row_and_cell_boundaries() -> None:
    import base64

    from app.services.gmail import extract_message

    html_body = """
    <html><body><table>
      <tr><td>Transaction Amount</td><td>36,281.56</td></tr>
      <tr><td>Transaction Currency</td><td>NGN</td></tr>
      <tr><td>Available Balance</td><td>3,414.87</td></tr>
    </table></body></html>
    """
    encoded = base64.urlsafe_b64encode(html_body.encode()).decode().rstrip("=")
    message = extract_message({
        "id": "gmail-table-message",
        "payload": {
            "mimeType": "text/html",
            "headers": [
                {"name": "From", "value": "alerts@bank.example"},
                {"name": "Subject", "value": "Debit Alert"},
                {"name": "Date", "value": "Tue, 1 Dec 2026 10:00:00 +0100"},
            ],
            "body": {"data": encoded},
        },
    })
    assert "Transaction Amount | 36,281.56" in message["body"]
    assert "Available Balance | 3,414.87" in message["body"]
    row = parse_bank_alert(
        sender=message["from"],
        subject=message["subject"],
        body=message["body"],
        email_date=message["date"],
    )
    assert row.amount == Decimal("36281.56")
    assert row.currency == "NGN"


def test_direction_uses_transaction_type_not_opposite_verb_in_narration() -> None:
    debit = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Transaction Notification",
        body=(
            "Transaction Type: DEBIT\n"
            "Transaction Amount NGN 500.00\n"
            "Transaction Currency NGN\n"
            "Transaction Narration: Refund for a previous purchase"
        ),
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert debit.type == "expense"

    credit = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Transaction Notification",
        body=(
            "Transaction Type: CREDIT\n"
            "Transaction Amount NGN 500.00\n"
            "Transaction Currency NGN\n"
            "Transaction Narration: Payment for purchase from merchant"
        ),
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert credit.type == "income"


def test_direction_ignores_transfer_and_refund_words_in_descriptive_fields() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Transaction Notification",
        body=(
            "Transaction Type CREDIT\n"
            "Transaction Amount NGN 750.00\n"
            "Transaction Currency NGN\n"
            "Beneficiary Details: Refund desk - transfer from merchant"
        ),
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert row.type == "income"


def test_direction_rejects_conflicting_authoritative_transaction_fields() -> None:
    with pytest.raises(ValueError, match="conflicting debit and credit"):
        parse_bank_alert(
            sender="alerts@bank.example",
            subject="Debit Alert",
            body=(
                "Transaction Type CREDIT\n"
                "Transaction Amount NGN 100.00\n"
                "Transaction Currency NGN"
            ),
            email_date="Tue, 1 Dec 2026 10:00:00 +0100",
        )


def test_direction_still_uses_plain_transaction_language_without_type_field() -> None:
    debit = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Payment confirmation",
        body="Your payment of USD 25.00 was successful.",
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    credit = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Money received",
        body="You received USD 25.00 from a customer.",
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert debit.type == "expense"
    assert credit.type == "income"



def test_direction_ignores_descriptive_field_direction_words() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Money received",
        body=(
            "Your account received USD 25.00.\n"
            "Description: Correction for account debited in error."
        ),
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert row.type == "income"


def test_direction_does_not_end_description_on_unlabelled_reference_word() -> None:
    row = parse_bank_alert(
        sender="alerts@bank.example",
        subject="Money received",
        body=(
            "You received USD 25.00.\n"
            "Description: Customer reference for previous purchase."
        ),
        email_date="Tue, 1 Dec 2026 10:00:00 +0100",
    )
    assert row.type == "income"


def test_direction_rejects_conflicting_direct_movements_with_authoritative_field() -> None:
    with pytest.raises(ValueError, match="conflicting debit and credit"):
        parse_bank_alert(
            sender="alerts@bank.example",
            subject="Debit Alert",
            body=(
                "Transaction Type: DEBIT\n"
                "Your account has been credited NGN 5,000.00."
            ),
            email_date="Tue, 1 Dec 2026 10:00:00 +0100",
        )


def test_gmail_diagnostic_timestamp_prefers_gmail_internal_date() -> None:
    from datetime import UTC, datetime

    from app.api.v1.gmail import _message_diagnostic_timestamps

    internal_ms = 1795683600000
    result = _message_diagnostic_timestamps({
        "internal_date": str(internal_ms),
        "date": "Thu, 26 Nov 2026 09:00:00 +0000",
    })
    expected = datetime.fromtimestamp(internal_ms / 1000, tz=UTC).isoformat()
    assert result["received_at"] == expected
    assert result["processed_at"] is not None
    assert result["processed_at"] != result["received_at"]

    fallback = _message_diagnostic_timestamps({
        "internal_date": "0",
        "date": "Thu, 26 Nov 2026 09:00:00 +0000",
    })
    assert fallback["received_at"] == "2026-11-26T09:00:00+00:00"


def test_gmail_sync_persists_outcomes_backlog_and_safe_message_timestamps(
    client: TestClient, monkeypatch
) -> None:
    from app.api.v1 import gmail as gmail_api
    from app.core.config import Settings
    from app.models.gmail import GmailConnection
    from app.models.household import Household
    from app.models.imports import ImportJob
    from tests.conftest import TestingSessionLocal

    register(client, "gmail-stage-four@example.com")
    with TestingSessionLocal() as db:
        household = db.query(Household).one()
        db.add(GmailConnection(
            household_id=household.id,
            enabled=True,
            email_address="alerts@example.com",
            refresh_token_encrypted="encrypted-placeholder",
        ))
        db.commit()

    settings = Settings(gmail_allowed_sender_domains="bank.example")
    monkeypatch.setattr(gmail_api, "get_settings", lambda: settings)
    monkeypatch.setattr(gmail_api, "decrypt_refresh_token", lambda _value: "refresh-token")
    monkeypatch.setattr(gmail_api, "refresh_access_token", lambda _value: "access-token")
    monkeypatch.setattr(
        gmail_api,
        "list_recent_messages",
        lambda *_args: [{"id": f"message-{index}"} for index in range(4)],
    )
    message_by_id = {
        "message-0": {
            "from": "alerts@bank.example",
            "subject": "Credit Alert",
            "body": "Your account was credited NGN 1,000.00 on 26/11/2026. Ref: SYNC12345",
            "date": "Thu, 26 Nov 2026 09:00:00 +0000",
            "message_id": "message-0",
            "authentication_results": "mx; dmarc=pass header.from=bank.example",
            "internal_date": "1795683600000",
        },
        "message-1": {
            "from": "alerts@bank.example",
            "subject": "Credit Alert",
            "body": "Your account was credited NGN 1,000.00 on 26/11/2026. Ref: SYNC12345",
            "date": "Thu, 26 Nov 2026 09:00:00 +0000",
            "message_id": "message-0",
            "authentication_results": "mx; dmarc=pass header.from=bank.example",
            "internal_date": "1795683601000",
        },
        "message-2": {
            "from": "alerts@bank.example",
            "subject": "Debit Alert",
            "body": (
                "Your account was debited NGN 1,000.00 and NGN 2,000.00 "
                "on 26/11/2026."
            ),
            "date": "Thu, 26 Nov 2026 09:00:00 +0000",
            "message_id": "message-2",
            "authentication_results": "mx; dmarc=pass header.from=bank.example",
            "internal_date": "1795683602000",
        },
        "message-3": {
            "from": "alerts@bank.example",
            "subject": "Monthly Statement Available",
            "body": "Your monthly statement is ready.",
            "date": "Thu, 26 Nov 2026 09:00:00 +0000",
            "message_id": "message-3",
            "authentication_results": "mx; dmarc=pass header.from=bank.example",
            "internal_date": "1795683603000",
        },
    }
    monkeypatch.setattr(gmail_api, "fetch_message", lambda _token, message_id: {"id": message_id})
    monkeypatch.setattr(gmail_api, "extract_message", lambda raw: message_by_id[raw["id"]])

    response = client.post("/api/v1/imports/gmail/sync")
    assert response.status_code == 200, response.text
    summary = response.json()
    assert summary["scanned"] == 4
    assert summary["queued"] == 1
    assert summary["duplicate"] == 1
    assert summary["rejected"] == 1
    assert summary["ignored"] == 1
    assert summary["pending_review_total"] == 1
    assert summary["rejected_total"] == 1

    status = client.get("/api/v1/imports/gmail/connection")
    assert status.status_code == 200
    assert status.json()["last_sync_summary"]["scanned"] == 4
    assert status.json()["last_sync_summary"]["duplicate"] == 1
    assert status.json()["last_sync_summary"]["last_checked_at"]
    assert status.json()["review_queue"] == {"pending_review": 1, "rejected": 1}

    with TestingSessionLocal() as db:
        jobs = db.query(ImportJob).filter(
            ImportJob.household_id == db.query(Household).one().id,
            ImportJob.source == "email",
        ).all()
        assert len(jobs) == 3
        for job in jobs:
            assert job.result.get("received_at")
            assert job.result.get("processed_at")
            assert "Your account was credited" not in str(job.result)
            assert "Your monthly statement is ready" not in str(job.result)
        rejected = next(job for job in jobs if job.status == "rejected")
        assert rejected.result["rejection"]["category"] == "amount"
        queued = next(job for job in jobs if job.status == "pending_review")
        assert queued.result["received_at"] == "2026-11-26T09:00:00+00:00"
        queued.status = "completed"
        db.add(queued)
        db.commit()

    refreshed_status = client.get("/api/v1/imports/gmail/connection")
    assert refreshed_status.status_code == 200
    assert refreshed_status.json()["last_sync_summary"]["scanned"] == 4
    assert refreshed_status.json()["review_queue"] == {
        "pending_review": 0,
        "rejected": 1,
    }
