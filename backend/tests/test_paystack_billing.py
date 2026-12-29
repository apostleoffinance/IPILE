import hashlib
import hmac
import time
from types import SimpleNamespace

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.csrf import csrf_exempt
from app.services import billing
from app.models.billing import BillingSubscription
from tests.conftest import TestingSessionLocal, register


def _configure_paystack(monkeypatch) -> str:
    secret = "sk_test_ipile_phase78_secret"
    monkeypatch.setenv("PAYSTACK_BILLING_ENABLED", "true")
    monkeypatch.setenv("PAYSTACK_WEBHOOK_SECRET", "whsec_test_ipile_phase78")
    monkeypatch.setenv("PAYSTACK_WEBHOOK_SECRET_PREVIOUS", "whsec_test_ipile_previous")
    monkeypatch.setenv("PAYSTACK_BILLING_ENABLED", "true")
    monkeypatch.setenv("PAYSTACK_SECRET_KEY", secret)
    monkeypatch.setenv("PAYSTACK_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("PAYSTACK_CALLBACK_URL", "https://staging.example.com/billing/callback")
    monkeypatch.setenv("PAYSTACK_FAMILY_PLAN_CODE", "PLN_test_family")
    monkeypatch.setenv("BILLING_TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    get_settings.cache_clear()
    return secret



def test_paystack_checkout_verification_cancellation_and_webhook_idempotency(
    client: TestClient, monkeypatch
) -> None:
    secret = _configure_paystack(monkeypatch)
    register(client, "phase78-billing@example.com")

    def fake_post(url, *, headers, json, timeout):
        if url.endswith("/transaction/initialize"):
            return SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {
                    "status": True,
                    "data": {
                        "reference": json["reference"],
                        "authorization_url": "https://checkout.paystack.com/test-session",
                    },
                },
            )
        assert url.endswith("/subscription/disable")
        assert json["code"] == "SUB_phase78"
        assert json["token"] == "private-email-token"
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"status": True, "message": "Subscription disabled"},
        )

    reference_holder: dict[str, str] = {}

    def capture_post(url, *, headers, json, timeout):
        response = fake_post(url, headers=headers, json=json, timeout=timeout)
        if url.endswith("/transaction/initialize"):
            reference_holder["reference"] = json["reference"]
        return response

    monkeypatch.setattr(billing.httpx, "post", capture_post)

    def fake_plan_get(url, *, headers, timeout):
        assert url.endswith("/plan/PLN_test_family")
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "plan_code": "PLN_test_family",
                    "amount": 1500000,
                    "interval": "monthly",
                    "currency": "NGN",
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", fake_plan_get)
    checkout = client.post("/api/v1/billing/checkout")
    assert checkout.status_code == 201, checkout.text
    assert checkout.json()["status"] == "pending"
    assert checkout.json()["authorization_url"].startswith("https://checkout.paystack.com/")

    retry = client.post("/api/v1/billing/checkout")
    assert retry.status_code == 201, retry.text
    assert retry.json()["reference"] == checkout.json()["reference"]

    reference = reference_holder["reference"]

    def fake_get(url, *, headers, timeout):
        assert url.endswith(f"/transaction/verify/{reference}")
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "id": 987654,
                    "reference": reference,
                    "status": "success",
                    "amount": 1500000,
                    "currency": "NGN",
                    "customer": {"customer_code": "CUS_phase78"},
                    "subscription": {
                        "subscription_code": "SUB_phase78",
                        "next_payment_date": "2027-01-29T00:00:00.000Z",
                        "email_token": "private-email-token",
                    },
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", fake_get)
    failed_charge_body = (
        b'{"event":"charge.failed","data":{"id":987653,'
        + b'"reference":"' + reference.encode() + b'","status":"failed"}}'
    )
    failed_charge_signature = hmac.new(
        secret.encode(), failed_charge_body, hashlib.sha512
    ).hexdigest()
    failed_charge_response = client.post(
        "/api/v1/billing/webhook",
        content=failed_charge_body,
        headers={
            "x-paystack-signature": failed_charge_signature,
            "content-type": "application/json",
        },
    )
    assert failed_charge_response.status_code == 200
    assert client.get("/api/v1/billing").json()["recent_payments"][0]["status"] == "failed"

    verified = client.get(f"/api/v1/billing/verify/{reference}")
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "success"
    snapshot = client.get("/api/v1/billing")
    assert snapshot.status_code == 200, snapshot.text
    assert snapshot.json()["plan"] == "family"
    assert snapshot.json()["billing_status"] == "active"
    assert snapshot.json()["checkout_available"] is True
    assert snapshot.json()["subscription"]["status"] == "active"

    renewal_body = (
        b'{"event":"charge.success","data":{"id":987655,'
        b'"reference":"RENEWAL_phase78","status":"success",'
        b'"amount":1500000,"currency":"NGN",'
        b'"customer":{"customer_code":"CUS_phase78"},'
        b'"plan":{"plan_code":"PLN_test_family"},'
        b'"subscription":{"subscription_code":"SUB_phase78",'
        b'"next_payment_date":"2027-02-01T00:00:00.000Z"},'
        b'"paid_at":"2027-01-01T00:00:00.000Z"}}'
    )
    renewal_signature = hmac.new(
        secret.encode(), renewal_body, hashlib.sha512
    ).hexdigest()
    renewal_response = client.post(
        "/api/v1/billing/webhook",
        content=renewal_body,
        headers={
            "x-paystack-signature": renewal_signature,
            "content-type": "application/json",
        },
    )
    assert renewal_response.status_code == 200, renewal_response.text
    assert len(client.get("/api/v1/billing").json()["recent_payments"]) == 2

    failed_invoice = (
        b'{"event":"invoice.payment_failed","data":{"id":9000,'
        b'"subscription_code":"SUB_phase78"}}'
    )
    failed_signature = hmac.new(
        secret.encode(), failed_invoice, hashlib.sha512
    ).hexdigest()
    failed_response = client.post(
        "/api/v1/billing/webhook",
        content=failed_invoice,
        headers={
            "x-paystack-signature": failed_signature,
            "content-type": "application/json",
        },
    )
    assert failed_response.status_code == 200, failed_response.text
    past_due = client.get("/api/v1/billing").json()
    assert past_due["plan"] == "pilot"
    assert past_due["billing_status"] == "past_due"

    invoice_success_body = (
        b'{"event":"charge.success","data":{"id":9002,'
        b'"reference":"RENEWAL_AFTER_FAILURE","status":"success",'
        b'"amount":1500000,"currency":"NGN",'
        b'"customer":{"customer_code":"CUS_phase78"},'
        b'"plan":{"plan_code":"PLN_test_family"},'
        b'"subscription":{"subscription_code":"SUB_phase78",'
        b'"next_payment_date":"2027-03-01T00:00:00.000Z"},'
        b'"paid_at":"2027-02-01T00:00:00.000Z"}}'
    )
    invoice_success_signature = hmac.new(
        secret.encode(), invoice_success_body, hashlib.sha512
    ).hexdigest()
    invoice_success_response = client.post(
        "/api/v1/billing/webhook",
        content=invoice_success_body,
        headers={
            "x-paystack-signature": invoice_success_signature,
            "content-type": "application/json",
        },
    )
    assert invoice_success_response.status_code == 200, invoice_success_response.text
    recovered = client.get("/api/v1/billing").json()
    assert recovered["plan"] == "family"
    assert recovered["billing_status"] == "active"
    assert any(
        payment["reference"] == "RENEWAL_AFTER_FAILURE"
        for payment in recovered["recent_payments"]
    )

    blocked_downgrade = client.post("/api/v1/billing/plan", json={"plan": "pilot"})
    assert blocked_downgrade.status_code == 409

    canceled = client.post("/api/v1/billing/cancel")
    assert canceled.status_code == 200, canceled.text
    assert canceled.json()["billing_status"] == "canceling"
    assert canceled.json()["subscription"]["cancel_at_period_end"] is True

    event_body = (
        b'{"event":"subscription.disable","data":{"id":9001,'
        b'"subscription_code":"SUB_phase78"}}'
    )
    signature = hmac.new(secret.encode(), event_body, hashlib.sha512).hexdigest()
    headers = {"x-paystack-signature": signature, "content-type": "application/json"}
    first = client.post("/api/v1/billing/webhook", content=event_body, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["duplicate"] is False
    second = client.post("/api/v1/billing/webhook", content=event_body, headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["duplicate"] is True

    final_snapshot = client.get("/api/v1/billing").json()
    assert final_snapshot["plan"] == "pilot"
    assert final_snapshot["billing_status"] == "canceled"
    get_settings.cache_clear()



def test_recurring_charge_success_restores_paid_access_after_failed_invoice(
    client: TestClient, monkeypatch
) -> None:
    secret = _configure_paystack(monkeypatch)
    register(client, "phase78-renewal@example.com")
    reference_holder: dict[str, str] = {}

    def fake_post(url, *, headers, json, timeout):
        reference_holder["reference"] = json["reference"]
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "reference": json["reference"],
                    "authorization_url": "https://checkout.paystack.com/renewal-session",
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "post", fake_post)
    checkout = client.post("/api/v1/billing/checkout")
    assert checkout.status_code == 201, checkout.text
    reference = reference_holder["reference"]

    def fake_get(url, *, headers, timeout):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "id": 987660,
                    "reference": reference,
                    "status": "success",
                    "amount": 1500000,
                    "currency": "NGN",
                    "customer": {"customer_code": "CUS_renewal"},
                    "subscription": {
                        "subscription_code": "SUB_renewal",
                        "email_token": "renewal-token",
                    },
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", fake_get)
    assert client.get(f"/api/v1/billing/verify/{reference}").status_code == 200

    failed = (
        b'{"event":"invoice.payment_failed","data":{"id":9100,'
        b'"subscription_code":"SUB_renewal"}}'
    )
    failed_sig = hmac.new(secret.encode(), failed, hashlib.sha512).hexdigest()
    failed_response = client.post(
        "/api/v1/billing/webhook", content=failed,
        headers={"x-paystack-signature": failed_sig, "content-type": "application/json"},
    )
    assert failed_response.status_code == 200, failed_response.text
    assert client.get("/api/v1/billing").json()["billing_status"] == "past_due"

    renewal = (
        b'{"event":"charge.success","data":{"id":987661,"reference":"renewal-reference-1",'
        b'"status":"success","amount":1500000,"currency":"NGN",'
        b'"customer":{"customer_code":"CUS_renewal"},"plan":"PLN_test_family"}}'
    )
    renewal_sig = hmac.new(secret.encode(), renewal, hashlib.sha512).hexdigest()
    response = client.post(
        "/api/v1/billing/webhook", content=renewal,
        headers={"x-paystack-signature": renewal_sig, "content-type": "application/json"},
    )
    assert response.status_code == 200, response.text
    snapshot = client.get("/api/v1/billing").json()
    assert snapshot["plan"] == "family"
    assert snapshot["billing_status"] == "active"
    assert any(
        payment["reference"] == "renewal-reference-1"
        for payment in snapshot["recent_payments"]
    )
    get_settings.cache_clear()


def test_invoice_update_reconciles_successful_renewal_without_charge_event(
    client: TestClient, monkeypatch
) -> None:
    secret = _configure_paystack(monkeypatch)
    register(client, "phase78-invoice-update@example.com")
    reference_holder: dict[str, str] = {}

    def fake_post(url, *, headers, json, timeout):
        reference_holder["reference"] = json["reference"]
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "reference": json["reference"],
                    "authorization_url": "https://checkout.paystack.com/invoice-update",
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "post", fake_post)
    checkout = client.post("/api/v1/billing/checkout")
    assert checkout.status_code == 201, checkout.text
    reference = reference_holder["reference"]

    def fake_get(url, *, headers, timeout):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "id": 987710,
                    "reference": reference,
                    "status": "success",
                    "amount": 1500000,
                    "currency": "NGN",
                    "customer": {"customer_code": "CUS_invoice_update"},
                    "subscription": {
                        "subscription_code": "SUB_invoice_update",
                        "email_token": "invoice-update-token",
                    },
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", fake_get)
    assert client.get(f"/api/v1/billing/verify/{reference}").status_code == 200

    invoice_body = (
        b'{"event":"invoice.update","data":{"id":987711,'
        b'"status":"success","paid":true,"amount":1500000,"currency":"NGN",'
        b'"paid_at":"2027-02-01T00:00:00.000Z",'
        b'"subscription":{"subscription_code":"SUB_invoice_update",'
        b'"next_payment_date":"2027-03-01T00:00:00.000Z"},'
        b'"customer":{"customer_code":"CUS_invoice_update"},'
        b'"transaction":{"reference":"INVOICE_UPDATE_RENEWAL",'
        b'"status":"success","amount":1500000,"currency":"NGN"}}}'
    )
    signature = hmac.new(secret.encode(), invoice_body, hashlib.sha512).hexdigest()
    response = client.post(
        "/api/v1/billing/webhook",
        content=invoice_body,
        headers={
            "x-paystack-signature": signature,
            "content-type": "application/json",
        },
    )
    assert response.status_code == 200, response.text
    snapshot = client.get("/api/v1/billing").json()
    assert snapshot["billing_status"] == "active"
    assert any(
        payment["reference"] == "INVOICE_UPDATE_RENEWAL"
        for payment in snapshot["recent_payments"]
    )
    get_settings.cache_clear()


def test_recurring_charge_is_retried_when_subscription_linkage_arrives_late(
    client: TestClient, monkeypatch
) -> None:
    secret = _configure_paystack(monkeypatch)
    email = "phase78-pending-renewal@example.com"
    register(client, email)
    reference_holder: dict[str, str] = {}

    def fake_post(url, *, headers, json, timeout):
        reference_holder["reference"] = json["reference"]
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "reference": json["reference"],
                    "authorization_url": "https://checkout.paystack.com/pending-renewal",
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "post", fake_post)
    checkout = client.post("/api/v1/billing/checkout")
    assert checkout.status_code == 201, checkout.text
    reference = reference_holder["reference"]

    def fake_get(url, *, headers, timeout):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "id": 987700,
                    "reference": reference,
                    "status": "success",
                    "amount": 1500000,
                    "currency": "NGN",
                    "customer": {"customer_code": "CUS_pending"},
                    "subscription": {
                        "subscription_code": "SUB_pending",
                        "email_token": "pending-token",
                    },
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", fake_get)
    assert client.get(f"/api/v1/billing/verify/{reference}").status_code == 200
    with TestingSessionLocal() as db:
        db.query(BillingSubscription).filter(
            BillingSubscription.subscription_code == "SUB_pending"
        ).delete(synchronize_session=False)
        db.commit()

    renewal_body = (
        b'{"event":"charge.success","data":{"id":987701,'
        b'"reference":"RETRY_LINKED_RENEWAL","status":"success",'
        b'"amount":1500000,"currency":"NGN",'
        b'"customer":{"customer_code":"CUS_pending"},'
        b'"plan":{"plan_code":"PLN_test_family"},'
        b'"subscription":{"subscription_code":"SUB_pending"},'
        b'"paid_at":"2027-02-01T00:00:00.000Z"}}'
    )
    renewal_signature = hmac.new(
        secret.encode(), renewal_body, hashlib.sha512
    ).hexdigest()
    first_delivery = client.post(
        "/api/v1/billing/webhook",
        content=renewal_body,
        headers={
            "x-paystack-signature": renewal_signature,
            "content-type": "application/json",
        },
    )
    assert first_delivery.status_code == 503, first_delivery.text

    failed_invoice_body = (
        b'{"event":"invoice.payment_failed","data":{"id":987703,'
        b'"subscription_code":"SUB_pending"}}'
    )
    failed_invoice_signature = hmac.new(
        secret.encode(), failed_invoice_body, hashlib.sha512
    ).hexdigest()
    failed_invoice = client.post(
        "/api/v1/billing/webhook",
        content=failed_invoice_body,
        headers={
            "x-paystack-signature": failed_invoice_signature,
            "content-type": "application/json",
        },
    )
    assert failed_invoice.status_code == 200, failed_invoice.text

    subscription_body = (
        b'{"event":"subscription.create","data":{"id":987702,'
        b'"subscription_code":"SUB_pending",'
        b'"customer":{"customer_code":"CUS_pending",'
        b'"email":"phase78-pending-renewal@example.com"},'
        b'"plan":{"plan_code":"PLN_test_family"},'
        b'"email_token":"pending-token"}}'
    )
    subscription_signature = hmac.new(
        secret.encode(), subscription_body, hashlib.sha512
    ).hexdigest()
    created = client.post(
        "/api/v1/billing/webhook",
        content=subscription_body,
        headers={
            "x-paystack-signature": subscription_signature,
            "content-type": "application/json",
        },
    )
    assert created.status_code == 200, created.text
    assert client.get("/api/v1/billing").json()["billing_status"] == "past_due"

    retry = client.post(
        "/api/v1/billing/webhook",
        content=renewal_body,
        headers={
            "x-paystack-signature": renewal_signature,
            "content-type": "application/json",
        },
    )
    assert retry.status_code == 200, retry.text
    snapshot = client.get("/api/v1/billing").json()
    assert snapshot["plan"] == "family"
    assert snapshot["billing_status"] == "active"
    assert any(
        payment["reference"] == "RETRY_LINKED_RENEWAL"
        for payment in snapshot["recent_payments"]
    )
    get_settings.cache_clear()


def test_paystack_webhook_rejects_invalid_signature(client: TestClient, monkeypatch) -> None:
    _configure_paystack(monkeypatch)
    response = client.post(
        "/api/v1/billing/webhook",
        content=b'{"event":"charge.success","data":{}}',
        headers={"x-paystack-signature": "invalid", "content-type": "application/json"},
    )
    assert response.status_code == 401
    get_settings.cache_clear()



def test_older_charge_cannot_reactivate_after_disable_webhook(
    client: TestClient, monkeypatch
) -> None:
    secret = _configure_paystack(monkeypatch)
    register(client, "phase78-billing-order@example.com")

    def fake_post(url, *, headers, json, timeout):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "reference": json["reference"],
                    "authorization_url": "https://checkout.paystack.com/ordered-session",
                },
            },
        )

    reference_holder: dict[str, str] = {}

    def capture_post(url, *, headers, json, timeout):
        reference_holder["reference"] = json["reference"]
        return fake_post(url, headers=headers, json=json, timeout=timeout)

    monkeypatch.setattr(billing.httpx, "post", capture_post)

    def fake_plan_get(url, *, headers, timeout):
        assert url.endswith("/plan/PLN_test_family")
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "plan_code": "PLN_test_family",
                    "amount": 1500000,
                    "interval": "monthly",
                    "currency": "NGN",
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", fake_plan_get)
    checkout = client.post("/api/v1/billing/checkout")
    assert checkout.status_code == 201, checkout.text
    reference = reference_holder["reference"]

    disable_body = (
        b'{"event":"subscription.disable","data":{"id":9010,'
        b'"subscription_code":"SUB_ordered"}}'
    )
    signature = hmac.new(secret.encode(), disable_body, hashlib.sha512).hexdigest()
    disabled = client.post(
        "/api/v1/billing/webhook",
        content=disable_body,
        headers={"x-paystack-signature": signature, "content-type": "application/json"},
    )
    assert disabled.status_code == 200, disabled.text

    def fake_get(url, *, headers, timeout):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "id": 987655,
                    "reference": reference,
                    "status": "success",
                    "amount": 1500000,
                    "currency": "NGN",
                    "customer": {"customer_code": "CUS_ordered"},
                    "subscription": {
                        "subscription_code": "SUB_ordered",
                        "email_token": "late-token",
                    },
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", fake_get)
    late_verify = client.get(f"/api/v1/billing/verify/{reference}")
    assert late_verify.status_code == 400
    assert client.get("/api/v1/billing").json()["plan"] == "pilot"
    assert client.get("/api/v1/billing").json()["checkout_available"] is False
    get_settings.cache_clear()




def test_paystack_modern_signature_header_uses_signing_secret(
    client: TestClient, monkeypatch
) -> None:
    _configure_paystack(monkeypatch)
    body = b'{"event":"ping","data":{}}'
    timestamp = str(int(time.time()))
    signed_payload = timestamp.encode() + b"." + body
    signing_secret = "whsec_test_ipile_phase78"
    signature = hmac.new(signing_secret.encode(), signed_payload, hashlib.sha512).hexdigest()
    response = client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={
            "paystack-signature": f"t={timestamp},v1=whk_current:{signature}",
            "content-type": "application/json",
        },
    )
    assert response.status_code == 200, response.text
    get_settings.cache_clear()


def test_paystack_modern_signature_accepts_previous_secret_during_rotation(
    client: TestClient, monkeypatch
) -> None:
    _configure_paystack(monkeypatch)
    body = b'{"event":"ping","data":{}}'
    timestamp = str(int(time.time()))
    signed_payload = timestamp.encode() + b"." + body
    previous_secret = "whsec_test_ipile_previous"
    signature = hmac.new(previous_secret.encode(), signed_payload, hashlib.sha512).hexdigest()
    response = client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={
            "paystack-signature": f"t={timestamp},v1=whk_previous:{signature}",
            "content-type": "application/json",
        },
    )
    assert response.status_code == 200, response.text
    get_settings.cache_clear()


def test_paystack_modern_signature_checks_every_rotation_signature(
    client: TestClient, monkeypatch
) -> None:
    _configure_paystack(monkeypatch)
    body = b'{"event":"ping","data":{}}'
    timestamp = str(int(time.time()))
    signed_payload = timestamp.encode() + b"." + body
    signing_secret = "whsec_test_ipile_phase78"
    valid = hmac.new(signing_secret.encode(), signed_payload, hashlib.sha512).hexdigest()
    response = client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={
            "paystack-signature": (
                f"t={timestamp},v1=whk_old:{'0' * 128},v1=whk_current:{valid}"
            ),
            "content-type": "application/json",
        },
    )
    assert response.status_code == 200, response.text
    get_settings.cache_clear()


def test_paystack_modern_signature_rejects_stale_timestamp(
    client: TestClient, monkeypatch
) -> None:
    _configure_paystack(monkeypatch)
    body = b'{"event":"ping","data":{}}'
    timestamp = str(int(time.time()) - 301)
    signed_payload = timestamp.encode() + b"." + body
    signing_secret = "whsec_test_ipile_phase78"
    signature = hmac.new(signing_secret.encode(), signed_payload, hashlib.sha512).hexdigest()
    response = client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={
            "paystack-signature": f"t={timestamp},v1=whk_current:{signature}",
            "content-type": "application/json",
        },
    )
    assert response.status_code == 401
    get_settings.cache_clear()


def test_paystack_webhook_is_csrf_exempt_but_signature_protected() -> None:
    assert csrf_exempt("/api/v1/billing/webhook") is True
    assert csrf_exempt("/api/v1/billing/checkout") is False



def test_checkout_stays_disabled_until_explicitly_enabled_with_complete_credentials(
    client: TestClient, monkeypatch
) -> None:
    _configure_paystack(monkeypatch)
    monkeypatch.setenv("PAYSTACK_BILLING_ENABLED", "false")
    get_settings.cache_clear()
    register(client, "phase78-billing-feature-flag@example.com")
    response = client.post("/api/v1/billing/checkout")
    assert response.status_code == 503
    snapshot = client.get("/api/v1/billing").json()
    assert snapshot["checkout_available"] is False
    assert snapshot["plan"] == "pilot"
    get_settings.cache_clear()


def test_checkout_stays_disabled_without_provider_secrets(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.delenv("PAYSTACK_BILLING_ENABLED", raising=False)
    monkeypatch.delenv("PAYSTACK_SECRET_KEY", raising=False)
    monkeypatch.delenv("PAYSTACK_WEBHOOK_SECRET", raising=False)
    monkeypatch.delenv("PAYSTACK_CALLBACK_URL", raising=False)
    monkeypatch.delenv("PAYSTACK_FAMILY_PLAN_CODE", raising=False)
    monkeypatch.delenv("BILLING_TOKEN_ENCRYPTION_KEY", raising=False)
    get_settings.cache_clear()
    register(client, "phase78-billing-disabled@example.com")
    response = client.post("/api/v1/billing/checkout")
    assert response.status_code == 503
    assert client.get("/api/v1/billing").json()["plan"] == "pilot"
    get_settings.cache_clear()



def test_checkout_rejects_mismatched_paystack_plan_before_payment(
    client: TestClient, monkeypatch
) -> None:
    _configure_paystack(monkeypatch)
    register(client, "phase78-plan-mismatch@example.com")

    def wrong_plan(url, *, headers, timeout):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "status": True,
                "data": {
                    "plan_code": "PLN_test_family",
                    "amount": 2500000,
                    "interval": "monthly",
                    "currency": "NGN",
                },
            },
        )

    monkeypatch.setattr(billing.httpx, "get", wrong_plan)
    response = client.post("/api/v1/billing/checkout")
    assert response.status_code == 503
    snapshot = client.get("/api/v1/billing").json()
    assert snapshot["plan"] == "pilot"
    assert snapshot["recent_payments"] == []
    get_settings.cache_clear()



def test_pausing_new_checkout_does_not_disable_signed_webhook_processing(
    client: TestClient, monkeypatch
) -> None:
    secret = _configure_paystack(monkeypatch)
    monkeypatch.setenv("PAYSTACK_BILLING_ENABLED", "false")
    get_settings.cache_clear()
    register(client, "phase78-billing-paused@example.com")
    body = b'{"event":"subscription.disable","data":{"id":9900,"subscription_code":"SUB_paused"}}'
    signature = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    response = client.post(
        "/api/v1/billing/webhook",
        content=body,
        headers={
            "x-paystack-signature": signature,
            "content-type": "application/json",
        },
    )
    assert response.status_code == 200, response.text
    assert client.get("/api/v1/billing").json()["checkout_available"] is False
    get_settings.cache_clear()
