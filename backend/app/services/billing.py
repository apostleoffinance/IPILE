import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.billing import BillingEvent, BillingPayment, BillingSubscription
from app.models.household import Household
from app.models.user import User
from app.services.audit import write_audit

PLANS = {
    "pilot": {
        "name": "Pilot",
        "price_monthly": "0.00",
        "currency": "NGN",
        "description": "Private pilot household — full engines, no charge.",
    },
    "family": {
        "name": "Family",
        "price_monthly": "15000.00",
        "currency": "NGN",
        "description": "Household plan billed monthly through Paystack.",
    },
}


def list_plans() -> list[dict]:
    return [{"id": key, **value} for key, value in PLANS.items()]


def billing_snapshot(household: Household, db: Session | None = None) -> dict:
    plan = PLANS.get(household.plan, PLANS["pilot"])
    subscription = None
    payments: list[dict] = []
    if db is not None:
        row = (
            db.query(BillingSubscription)
            .filter(BillingSubscription.household_id == household.id)
            .first()
        )
        if row:
            subscription = {
                "provider": row.provider,
                "plan": row.plan,
                "status": row.status,
                "next_payment_date": row.next_payment_date,
                "current_period_end": row.current_period_end,
                "cancel_at_period_end": row.cancel_at_period_end,
            }
        payments = [
            {
                "reference": payment.reference,
                "plan": payment.plan,
                "amount": str(payment.amount),
                "currency": payment.currency,
                "status": payment.status,
                "paid_at": payment.paid_at,
                "created_at": payment.created_at,
            }
            for payment in (
                db.query(BillingPayment)
                .filter(BillingPayment.household_id == household.id)
                .order_by(BillingPayment.created_at.desc())
                .limit(10)
                .all()
            )
        ]
    return {
        "household_id": str(household.id),
        "plan": household.plan,
        "plan_name": plan["name"],
        "price_monthly": plan["price_monthly"],
        "currency": plan["currency"],
        "billing_status": household.billing_status,
        "plans": list_plans(),
        "subscription": subscription,
        "recent_payments": payments,
    }


def _encrypt_token(settings: Settings, value: str | None) -> str | None:
    if not value:
        return None
    if not settings.billing_token_encryption_key:
        raise ValueError("Billing token encryption is not configured.")
    return Fernet(settings.billing_token_encryption_key.encode("ascii")).encrypt(
        value.encode("utf-8")
    ).decode("ascii")


def _decrypt_token(settings: Settings, value: str | None) -> str:
    if not value or not settings.billing_token_encryption_key:
        raise ValueError("Subscription cancellation is not configured.")
    try:
        return Fernet(settings.billing_token_encryption_key.encode("ascii")).decrypt(
            value.encode("ascii")
        ).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeEncodeError) as exc:
        raise ValueError("Stored billing token could not be decrypted.") from exc


def start_paystack_checkout(
    db: Session,
    household: Household,
    user: User,
    settings: Settings,
) -> BillingPayment:
    if not settings.paystack_checkout_enabled:
        raise ValueError("Paystack checkout is not configured.")
    if household.base_currency != "NGN":
        raise ValueError(
            "The Family plan is currently priced in NGN; "
            "this household uses another base currency."
        )
    try:
        plan_response = httpx.get(
            f"https://api.paystack.co/plan/{settings.paystack_family_plan_code}",
            headers={"Authorization": f"Bearer {settings.paystack_secret_key}"},
            timeout=20.0,
        )
        plan_response.raise_for_status()
        plan_body = plan_response.json()
        plan_data = plan_body.get("data") if isinstance(plan_body, dict) else None
        if (
            not isinstance(plan_body, dict)
            or plan_body.get("status") is not True
            or not isinstance(plan_data, dict)
        ):
            raise ValueError("Paystack did not return a valid recurring plan.")
        plan_amount = int(plan_data.get("amount") or 0)
        plan_interval = str(plan_data.get("interval") or "").lower()
        plan_currency = str(plan_data.get("currency") or "NGN").upper()
        returned_plan_code = str(plan_data.get("plan_code") or settings.paystack_family_plan_code)
        if (
            plan_amount != int(Decimal(PLANS["family"]["price_monthly"]) * 100)
            or plan_interval != "monthly"
            or plan_currency != "NGN"
            or returned_plan_code != settings.paystack_family_plan_code
        ):
            raise ValueError(
                "Configured Paystack plan must be the NGN 15,000 monthly Family plan."
            )
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise ValueError("Could not validate the configured Paystack Family plan.") from exc

    existing_subscription = (
        db.query(BillingSubscription)
        .filter(BillingSubscription.household_id == household.id)
        .first()
    )
    if household.plan == "family" or (
        existing_subscription is not None
        and existing_subscription.status in {"active", "past_due", "canceling"}
    ):
        raise ValueError(
            "This household already has a Family subscription. Manage or cancel it first."
        )
    recent_cutoff = datetime.now(UTC) - timedelta(minutes=15)
    existing = (
        db.query(BillingPayment)
        .filter(
            BillingPayment.household_id == household.id,
            BillingPayment.status == "pending",
            BillingPayment.authorization_url.is_not(None),
            BillingPayment.created_at >= recent_cutoff,
        )
        .order_by(BillingPayment.created_at.desc())
        .first()
    )
    if existing is not None:
        return existing
    amount = Decimal(PLANS["family"]["price_monthly"])
    reference = f"IPILE-{uuid4().hex}"
    payment = BillingPayment(
        household_id=household.id,
        user_id=user.id,
        provider="paystack",
        reference=reference,
        plan="family",
        amount=amount,
        currency="NGN",
        status="pending",
    )
    db.add(payment)
    db.flush()
    try:
        response = httpx.post(
            "https://api.paystack.co/transaction/initialize",
            headers={"Authorization": f"Bearer {settings.paystack_secret_key}"},
            json={
                "email": user.email,
                "amount": int(amount * 100),
                "currency": "NGN",
                "reference": reference,
                "callback_url": settings.paystack_callback_url,
                "plan": settings.paystack_family_plan_code,
                "metadata": {
                    "household_id": str(household.id),
                    "plan": "family",
                    "product": "ipile",
                },
            },
            timeout=20.0,
        )
        response.raise_for_status()
        body = response.json()
        data = body.get("data") if isinstance(body, dict) else None
        if (
            not isinstance(body, dict)
            or body.get("status") is not True
            or not isinstance(data, dict)
            or data.get("reference") != reference
            or not data.get("authorization_url")
        ):
            raise ValueError("Paystack did not return a valid checkout session.")
        authorization_url = urlsplit(str(data["authorization_url"]))
        if (
            authorization_url.scheme.lower() != "https"
            or authorization_url.hostname != "checkout.paystack.com"
            or authorization_url.username
            or authorization_url.password
        ):
            raise ValueError("Paystack returned an untrusted checkout URL.")
        payment.authorization_url = str(data["authorization_url"])
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        payment.status = "failed"
        db.add(payment)
        write_audit(
            db,
            household_id=household.id,
            user_id=user.id,
            action="checkout_failed",
            entity_type="billing_payment",
            entity_id=payment.id,
            detail={"provider": "paystack", "plan": "family"},
        )
        db.flush()
        raise ValueError(
            "Could not initialise Paystack checkout. No subscription was activated."
        ) from exc

    db.add(payment)
    write_audit(
        db,
        household_id=household.id,
        user_id=user.id,
        action="checkout_started",
        entity_type="billing_payment",
        entity_id=payment.id,
        detail={"provider": "paystack", "plan": "family", "amount": str(amount)},
    )
    db.flush()
    return payment


def _activate_payment(
    db: Session,
    payment: BillingPayment,
    data: dict[str, Any],
    settings: Settings,
) -> bool:
    if payment.status == "reversed":
        return False
    reversed_event = (
        db.query(BillingEvent)
        .filter(
            BillingEvent.event_type.in_(["charge.dispute.create", "refund.processed"]),
            BillingEvent.reference == payment.reference,
        )
        .first()
    )
    if reversed_event is not None:
        return False
    expected_kobo = int(Decimal(str(payment.amount)) * 100)
    try:
        received_kobo = int(data.get("amount") or 0)
    except (TypeError, ValueError):
        return False
    metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    customer_data = data.get("customer") if isinstance(data.get("customer"), dict) else {}
    user = db.get(User, payment.user_id)
    metadata_household_id = str(metadata.get("household_id") or "")
    customer_email = str(customer_data.get("email") or "").strip().lower()
    if (
        data.get("status") != "success"
        or data.get("reference") != payment.reference
        or received_kobo != expected_kobo
        or str(data.get("currency") or "").upper() != payment.currency
        or (
            metadata_household_id
            and metadata_household_id != str(payment.household_id)
        )
        or (
            customer_email
            and (user is None or customer_email != user.email.strip().lower())
        )
    ):
        return False
    if payment.status == "success":
        return True
    household = db.get(Household, payment.household_id)
    if household is None or household.deleted_at is not None:
        return False
    subscription_data = (
        data.get("subscription") if isinstance(data.get("subscription"), dict) else {}
    )
    subscription_code = (
        subscription_data.get("subscription_code") or data.get("subscription_code")
    )
    customer = data.get("customer") if isinstance(data.get("customer"), dict) else {}
    customer_code = customer.get("customer_code")
    canceled_event = None
    event_references = [str(value) for value in (subscription_code, customer_code) if value]
    if event_references:
        canceled_event = (
            db.query(BillingEvent)
            .filter(
                BillingEvent.event_type == "subscription.disable",
                BillingEvent.reference.in_(event_references),
            )
            .first()
        )
    if canceled_event is not None:
        return False
    nonrenew_event = None
    if event_references:
        nonrenew_event = (
            db.query(BillingEvent)
            .filter(
                BillingEvent.event_type == "subscription.not_renew",
                BillingEvent.reference.in_(event_references),
            )
            .first()
        )
    existing_subscription = (
        db.query(BillingSubscription)
        .filter(BillingSubscription.household_id == household.id)
        .with_for_update()
        .first()
    )
    if (
        existing_subscription is not None
        and existing_subscription.status in {"canceled", "expired"}
        and existing_subscription.updated_at is not None
        and payment.created_at is not None
    ):
        try:
            if payment.created_at <= existing_subscription.updated_at:
                return False
        except TypeError:
            return False
    provider_paid_at = (
        _parse_provider_datetime(data.get("paid_at") or data.get("paidAt"))
        or datetime.now(UTC)
    )
    if (
        existing_subscription is not None
        and existing_subscription.status in {"past_due", "canceling"}
        and existing_subscription.updated_at is not None
    ):
        try:
            if provider_paid_at <= existing_subscription.updated_at:
                return False
        except TypeError:
            return False
    nonrenew_requested = (
        nonrenew_event is not None
        or (
            existing_subscription is not None
            and existing_subscription.cancel_at_period_end
        )
    )
    previous_status = household.billing_status
    payment.status = "success"
    payment.provider_transaction_id = str(data.get("id") or "") or None
    payment.subscription_code = (
        str(subscription_code) if subscription_code else payment.subscription_code
    )
    payment.paid_at = provider_paid_at
    household.plan = payment.plan
    household.billing_status = "canceling" if nonrenew_requested else "active"
    db.add(payment)
    db.add(household)

    if customer_code or subscription_code:
        subscription = (
            db.query(BillingSubscription)
            .filter(BillingSubscription.household_id == household.id)
            .first()
        )
        if subscription is None:
            subscription = BillingSubscription(
                household_id=household.id,
                provider="paystack",
                plan=payment.plan,
                status="active",
            )
        subscription.customer_code = (
            str(customer_code) if customer_code else subscription.customer_code
        )
        subscription.subscription_code = (
            str(subscription_code) if subscription_code else subscription.subscription_code
        )
        subscription.plan_code = settings.paystack_family_plan_code
        subscription.status = "canceling" if nonrenew_requested else "active"
        subscription.cancel_at_period_end = nonrenew_requested
        if nonrenew_requested:
            household.billing_status = "canceling"
        next_date = subscription_data.get("next_payment_date") or data.get("next_payment_date")
        if next_date:
            try:
                subscription.next_payment_date = datetime.fromisoformat(
                    str(next_date).replace("Z", "+00:00")
                )
                subscription.current_period_end = subscription.next_payment_date
            except ValueError:
                pass
        email_token = subscription_data.get("email_token") or data.get("email_token")
        if email_token:
            subscription.email_token_encrypted = _encrypt_token(settings, str(email_token))
        db.add(subscription)

    write_audit(
        db,
        household_id=household.id,
        user_id=payment.user_id,
        action="activate",
        entity_type="billing_subscription",
        entity_id=household.id,
        detail={
            "provider": "paystack",
            "plan": payment.plan,
            "payment_reference": payment.reference,
            "previous_status": previous_status,
        },
    )
    return True


def verify_paystack_payment(
    db: Session,
    household: Household,
    user: User,
    reference: str,
    settings: Settings,
) -> BillingPayment:
    if not settings.paystack_credentials_configured:
        raise ValueError("Paystack billing is not configured.")
    payment = (
        db.query(BillingPayment)
        .filter(
            BillingPayment.household_id == household.id,
            BillingPayment.reference == reference,
        )
        .with_for_update()
        .first()
    )
    if payment is None:
        raise ValueError("Payment reference not found for this household.")
    if payment.status == "success":
        return payment
    try:
        response = httpx.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {settings.paystack_secret_key}"},
            timeout=20.0,
        )
        response.raise_for_status()
        body = response.json()
        data = body.get("data") if isinstance(body, dict) else None
        if (
            not isinstance(body, dict)
            or body.get("status") is not True
            or not isinstance(data, dict)
        ):
            raise ValueError("Paystack verification did not return a valid transaction.")
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise ValueError("Could not verify payment with Paystack.") from exc

    provider_status = str(data.get("status") or "").lower()
    if provider_status in {"pending", "ongoing", "processing"}:
        return payment
    if provider_status in {"failed", "abandoned"}:
        payment.status = "failed"
        db.add(payment)
        db.flush()
        return payment
    if not _activate_payment(db, payment, data, settings):
        raise ValueError("Payment is not successful or amount/currency/reference did not match.")
    db.flush()
    return payment


def verify_paystack_webhook_signature(
    raw_body: bytes,
    signature_header: str,
    signing_secrets: list[str],
    *,
    tolerance_seconds: int = 300,
) -> bool:
    """Verify Paystack's timestamped Paystack-Signature header, including rotation."""
    if not raw_body or not signature_header or not signing_secrets:
        return False

    timestamp_values: list[str] = []
    signature_values: list[str] = []
    for item in signature_header.split(","):
        value = item.strip()
        if value.startswith("t="):
            timestamp_values.append(value[2:])
        elif value.startswith("v1="):
            signature_values.append(value[3:])

    if len(timestamp_values) != 1 or not signature_values:
        return False
    timestamp_text = timestamp_values[0]
    if not timestamp_text.isdigit():
        return False
    timestamp = int(timestamp_text)
    now = int(datetime.now(UTC).timestamp())
    if abs(now - timestamp) > tolerance_seconds:
        return False

    signed_payload = timestamp_text.encode("ascii") + b"." + raw_body
    active_secrets = [secret for secret in signing_secrets if secret]
    for value in signature_values:
        if ":" not in value:
            continue
        key_id, received = value.split(":", 1)
        if not key_id.startswith("whk_") or len(received) != 128:
            continue
        if any(char not in "0123456789abcdef" for char in received):
            continue
        for secret in active_secrets:
            expected = hmac.new(
                secret.encode("utf-8"), signed_payload, hashlib.sha512
            ).hexdigest()
            if hmac.compare_digest(expected, received):
                return True
    return False


def verify_paystack_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    if not raw_body or not signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def _parse_provider_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _activate_recurring_charge(
    db: Session,
    data: dict[str, Any],
    reference: str | None,
    settings: Settings,
) -> bool | None:
    """Apply a verified renewal; None means wait for subscription.create and retry."""
    if str(data.get("status") or "").lower() != "success" or not reference:
        return False

    customer = data.get("customer") if isinstance(data.get("customer"), dict) else {}
    customer_code = str(customer.get("customer_code") or "")
    raw_plan = data.get("plan")
    plan_data = raw_plan if isinstance(raw_plan, dict) else (
        data.get("plan_object") if isinstance(data.get("plan_object"), dict) else {}
    )
    plan_code = str(
        plan_data.get("plan_code")
        or (raw_plan if isinstance(raw_plan, str) else "")
    )
    raw_subscription = data.get("subscription")
    subscription_data = raw_subscription if isinstance(raw_subscription, dict) else {}
    subscription_code = str(
        data.get("subscription_code")
        or subscription_data.get("subscription_code")
        or ""
    )

    if not customer_code and not subscription_code:
        return False
    if plan_code and plan_code != settings.paystack_family_plan_code:
        return False

    query = db.query(BillingSubscription).filter(
        BillingSubscription.plan == "family"
    )
    if subscription_code:
        query = query.filter(
            BillingSubscription.subscription_code == subscription_code
        )
    else:
        query = query.filter(
            BillingSubscription.customer_code == customer_code
        )
        if plan_code:
            query = query.filter(BillingSubscription.plan_code == plan_code)
    candidates = query.with_for_update().all()
    if not candidates:
        if subscription_code and customer_code:
            current_for_customer = (
                db.query(BillingSubscription)
                .filter(
                    BillingSubscription.customer_code == customer_code,
                    BillingSubscription.plan == "family",
                )
                .first()
            )
            if (
                current_for_customer is not None
                and current_for_customer.subscription_code
                and current_for_customer.subscription_code != subscription_code
            ):
                return False
        # Paystack may deliver charge.success before subscription.create.
        # Do not acknowledge it as permanently rejected; allow provider retry.
        return None
    if len(candidates) != 1:
        return False
    subscription = candidates[0]
    if customer_code and subscription.customer_code != customer_code:
        return False
    if (
        subscription.status in {"canceled", "expired"}
        or subscription.plan_code != settings.paystack_family_plan_code
        or (plan_code and subscription.plan_code != plan_code)
    ):
        return False

    try:
        received_amount = int(data.get("amount") or 0)
    except (TypeError, ValueError):
        return False
    expected_amount = int(Decimal(PLANS["family"]["price_monthly"]) * 100)
    if (
        received_amount != expected_amount
        or str(data.get("currency") or "").upper() != "NGN"
    ):
        return False

    provider_id = str(data.get("id") or "")
    if provider_id:
        prior_provider_payment = (
            db.query(BillingPayment)
            .filter(
                BillingPayment.provider == "paystack",
                BillingPayment.provider_transaction_id == provider_id,
            )
            .first()
        )
        if prior_provider_payment is not None:
            return (
                prior_provider_payment.status == "success"
                and prior_provider_payment.reference == reference
            )
    prior_reference_payment = (
        db.query(BillingPayment)
        .filter(BillingPayment.reference == reference)
        .first()
    )
    if prior_reference_payment is not None:
        return prior_reference_payment.status == "success"

    prior_payment = (
        db.query(BillingPayment)
        .filter(
            BillingPayment.household_id == subscription.household_id,
            BillingPayment.status == "success",
        )
        .order_by(BillingPayment.paid_at.desc())
        .first()
    )
    if prior_payment is None:
        # Initial payment confirmation may still be arriving.
        return None

    paid_at = (
        _parse_provider_datetime(data.get("paid_at") or data.get("paidAt"))
        or datetime.now(UTC)
    )
    last_state_change = subscription.updated_at
    if (
        last_state_change is not None
        and not data.get("_retrying_pending")
        and (subscription.status == "past_due" or not subscription_code)
    ):
        if last_state_change.tzinfo is None:
            last_state_change = last_state_change.replace(tzinfo=UTC)
        if paid_at <= last_state_change:
            return False

    household = db.get(Household, subscription.household_id)
    if household is None or household.deleted_at is not None:
        return False

    renewal = BillingPayment(
        household_id=subscription.household_id,
        user_id=prior_payment.user_id,
        provider="paystack",
        reference=reference,
        provider_transaction_id=provider_id or None,
        subscription_code=subscription_code or subscription.subscription_code,
        plan="family",
        amount=Decimal(PLANS["family"]["price_monthly"]),
        currency="NGN",
        status="success",
        paid_at=paid_at,
    )
    subscription.status = "canceling" if subscription.cancel_at_period_end else "active"
    next_date = (
        subscription_data.get("next_payment_date")
        or data.get("next_payment_date")
    )
    parsed_next_date = _parse_provider_datetime(next_date)
    if parsed_next_date:
        subscription.next_payment_date = parsed_next_date
        subscription.current_period_end = parsed_next_date

    household.plan = "family"
    household.billing_status = (
        "canceling" if subscription.cancel_at_period_end else "active"
    )
    db.add_all([renewal, subscription, household])
    write_audit(
        db,
        household_id=household.id,
        user_id=None,
        action="renewal_paid",
        entity_type="billing_subscription",
        entity_id=subscription.id,
        detail={
            "provider": "paystack",
            "payment_reference": reference,
            "provider_transaction_id": provider_id or None,
            "amount": str(renewal.amount),
            "currency": renewal.currency,
        },
    )
    return True



def _paystack_event_matches_confirmed_payment(
    payment: BillingPayment, data: dict[str, Any]
) -> bool:
    if str(data.get("status") or "").lower() != "success":
        return False
    try:
        amount_kobo = int(data.get("amount") or 0)
    except (TypeError, ValueError):
        return False
    if (
        amount_kobo != int(payment.amount * 100)
        or str(data.get("currency") or "").upper() != payment.currency.upper()
    ):
        return False
    provider_id = str(data.get("id") or "")
    if (
        payment.provider_transaction_id
        and provider_id
        and payment.provider_transaction_id != provider_id
    ):
        return False
    return True


def process_paystack_event(
    db: Session,
    payload: dict[str, Any],
    raw_body: bytes,
    settings: Settings,
) -> bool | None:
    event_type = str(payload.get("event") or "unknown")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    subscription_data = (
        data.get("subscription")
        if isinstance(data.get("subscription"), dict)
        else {}
    )
    customer = data.get("customer") if isinstance(data.get("customer"), dict) else {}
    transaction_data = (
        data.get("transaction")
        if isinstance(data.get("transaction"), dict)
        else {}
    )
    event_subscription_code = (
        data.get("subscription_code")
        or subscription_data.get("subscription_code")
    )
    if event_type == "charge.success":
        # A charge must have its own transaction reference; never substitute a
        # subscription or customer identifier as a payment reference.
        reference_value = data.get("reference") or transaction_data.get("reference")
    elif event_type.startswith(("subscription.", "invoice.")):
        reference_value = (
            event_subscription_code
            or customer.get("customer_code")
            or data.get("reference")
            or transaction_data.get("reference")
        )
    else:
        reference_value = (
            data.get("reference")
            or transaction_data.get("reference")
            or event_subscription_code
            or customer.get("customer_code")
        )
    reference = str(reference_value or "") or None
    provider_id = data.get("id")
    event_key = (
        f"paystack:{event_type}:{provider_id}"
        if provider_id is not None
        else "paystack:" + hashlib.sha256(raw_body).hexdigest()
    )
    existing = (
        db.query(BillingEvent)
        .filter(BillingEvent.provider_event_key == event_key)
        .with_for_update()
        .first()
    )
    if existing is not None and existing.status not in {"pending", "processing"}:
        return False
    retrying_pending = existing is not None and existing.status == "pending"

    if existing is not None:
        event = existing
        event.status = "processing"
    else:
        event = BillingEvent(
            provider_event_key=event_key,
            event_type=event_type,
            reference=reference,
            status="processing",
        )
        db.add(event)
        db.flush()

    if event_type == "charge.success":
        payment = (
            db.query(BillingPayment)
            .filter(BillingPayment.reference == reference)
            .with_for_update()
            .first()
        )
        if payment is not None and payment.status == "success":
            activated = _paystack_event_matches_confirmed_payment(payment, data)
        elif payment is not None:
            activated = _activate_payment(db, payment, data, settings)
        else:
            renewal_data = (
                {**data, "_retrying_pending": True}
                if retrying_pending
                else data
            )
            activated = _activate_recurring_charge(
                db, renewal_data, reference, settings
            )
        if activated is None:
            event.status = "pending"
            db.add(event)
            return None
        if not activated:
            event.status = "rejected"
        elif payment is not None:
            transaction_id = str(data.get("id") or "")
            if transaction_id and not payment.provider_transaction_id:
                payment.provider_transaction_id = transaction_id
            if not payment.subscription_code:
                payment.subscription_code = str(
                    data.get("subscription_code")
                    or (
                        data.get("subscription", {}).get("subscription_code")
                        if isinstance(data.get("subscription"), dict)
                        else ""
                    )
                    or ""
                ) or None
            db.add(payment)
    elif event_type == "invoice.update":
        invoice_paid = (
            str(data.get("status") or "").lower() == "success"
            and data.get("paid") in (True, 1, "1", "true")
        ) or str(transaction_data.get("status") or "").lower() == "success"
        if not invoice_paid:
            event.status = "ignored"
        else:
            normalized_data = {**data}
            normalized_data["status"] = "success"
            normalized_data["reference"] = (
                transaction_data.get("reference") or data.get("reference")
            )
            normalized_data["amount"] = (
                transaction_data.get("amount") or data.get("amount")
            )
            normalized_data["currency"] = (
                transaction_data.get("currency") or data.get("currency")
            )
            normalized_data["id"] = (
                transaction_data.get("id") or data.get("transaction_id")
            )
            normalized_data["paid_at"] = (
                data.get("paid_at")
                or data.get("paidAt")
                or transaction_data.get("paid_at")
            )
            invoice_reference = str(normalized_data.get("reference") or "") or None
            if invoice_reference is None:
                event.status = "rejected"
            else:
                payment = (
                    db.query(BillingPayment)
                    .filter(BillingPayment.reference == invoice_reference)
                    .with_for_update()
                    .first()
                )
                if payment is not None and payment.status == "success":
                    activated = _paystack_event_matches_confirmed_payment(
                        payment, normalized_data
                    )
                elif payment is not None:
                    activated = _activate_payment(
                        db, payment, normalized_data, settings
                    )
                else:
                    renewal_data = (
                        {**normalized_data, "_retrying_pending": True}
                        if retrying_pending
                        else normalized_data
                    )
                    activated = _activate_recurring_charge(
                        db, renewal_data, invoice_reference, settings
                    )
                if activated is None:
                    event.status = "pending"
                    db.add(event)
                    return None
                if not activated:
                    event.status = "rejected"
                elif payment is not None:
                    transaction_id = str(normalized_data.get("id") or "")
                    if transaction_id and not payment.provider_transaction_id:
                        payment.provider_transaction_id = transaction_id
                    if not payment.subscription_code:
                        subscription_data = (
                            normalized_data.get("subscription")
                            if isinstance(normalized_data.get("subscription"), dict)
                            else {}
                        )
                        payment.subscription_code = str(
                            subscription_data.get("subscription_code") or ""
                        ) or None
                    db.add(payment)
    elif event_type == "charge.failed":
        payment = (
            db.query(BillingPayment)
            .filter(BillingPayment.reference == reference)
            .with_for_update()
            .first()
        )
        if payment is not None and payment.status == "pending":
            payment.status = "failed"
            db.add(payment)
        else:
            event.status = "ignored"
    else:
        subscription_code = event_subscription_code
        customer_code = customer.get("customer_code")
        subscription = None
        if subscription_code:
            subscription = (
                db.query(BillingSubscription)
                .filter(
                    BillingSubscription.subscription_code == str(subscription_code)
                )
                .with_for_update()
                .first()
            )
        if subscription is None and event_type == "subscription.create" and customer_code:
            candidate = (
                db.query(BillingSubscription)
                .filter(BillingSubscription.customer_code == str(customer_code))
                .with_for_update()
                .first()
            )
            if candidate is not None and (
                candidate.subscription_code is None
                or candidate.subscription_code == str(subscription_code or "")
            ):
                subscription = candidate
        elif (
            subscription is None
            and not subscription_code
            and event_type not in {"charge.dispute.create", "refund.processed"}
            and customer_code
        ):
            subscription = (
                db.query(BillingSubscription)
                .filter(BillingSubscription.customer_code == str(customer_code))
                .with_for_update()
                .first()
            )
        if subscription is None and event_type == "subscription.create":
            customer = data.get("customer") if isinstance(data.get("customer"), dict) else {}
            email = str(customer.get("email") or "").strip().lower()
            if email:
                users = (
                    db.query(User)
                    .filter(func.lower(User.email) == email)
                    .all()
                )
                user_ids = [user.id for user in users]
                if user_ids:
                    recent_payment_cutoff = datetime.now(UTC) - timedelta(days=7)
                    successful_payments = (
                        db.query(BillingPayment)
                        .filter(
                            BillingPayment.user_id.in_(user_ids),
                            BillingPayment.status.in_(["pending", "success"]),
                            BillingPayment.created_at >= recent_payment_cutoff,
                        )
                        .order_by(BillingPayment.paid_at.desc())
                        .limit(20)
                        .all()
                    )
                    household_ids = {payment.household_id for payment in successful_payments}
                    if len(household_ids) == 1:
                        household_id = next(iter(household_ids))
                        prior_disable = (
                            db.query(BillingEvent)
                            .filter(
                                BillingEvent.event_type == "subscription.disable",
                                BillingEvent.reference == str(subscription_code or ""),
                            )
                            .first()
                        )
                        prior_nonrenew = (
                            db.query(BillingEvent)
                            .filter(
                                BillingEvent.event_type == "subscription.not_renew",
                                BillingEvent.reference == str(subscription_code or ""),
                            )
                            .first()
                        )
                        prior_invoice_failure = (
                            db.query(BillingEvent)
                            .filter(
                                BillingEvent.event_type == "invoice.payment_failed",
                                BillingEvent.reference == str(subscription_code or ""),
                            )
                            .first()
                        )
                        initial_status = (
                            "canceled"
                            if prior_disable is not None
                            else "canceling"
                            if prior_nonrenew is not None
                            else "past_due"
                            if prior_invoice_failure is not None
                            else "active"
                        )
                        existing_for_household = (
                            db.query(BillingSubscription)
                            .filter(BillingSubscription.household_id == household_id)
                            .with_for_update()
                            .first()
                        )
                        if (
                            existing_for_household is not None
                            and existing_for_household.status
                            not in {"canceled", "expired"}
                        ):
                            event.status = "ignored"
                            db.add(event)
                            return True
                        if existing_for_household is not None:
                            subscription = existing_for_household
                            subscription.provider = "paystack"
                            subscription.plan = "family"
                            subscription.status = initial_status
                            subscription.subscription_code = (
                                str(subscription_code) if subscription_code else None
                            )
                            subscription.cancel_at_period_end = (
                                prior_nonrenew is not None
                            )
                        else:
                            subscription = BillingSubscription(
                                household_id=household_id,
                                provider="paystack",
                                plan="family",
                                status=initial_status,
                                subscription_code=(
                                    str(subscription_code) if subscription_code else None
                                ),
                                cancel_at_period_end=prior_nonrenew is not None,
                            )
                            db.add(subscription)
                        db.flush()

        if subscription is not None:
            household = db.get(Household, subscription.household_id)
            if event_type == "subscription.create":
                if subscription.status in {"canceled", "expired"}:
                    latest_payment = (
                        db.query(BillingPayment)
                        .filter(
                            BillingPayment.household_id == subscription.household_id,
                            BillingPayment.status == "success",
                        )
                        .order_by(BillingPayment.paid_at.desc())
                        .first()
                    )
                    if (
                        latest_payment is None
                        or latest_payment.paid_at is None
                        or subscription.updated_at is None
                        or latest_payment.paid_at <= subscription.updated_at
                    ):
                        event.status = "ignored"
                        db.add(event)
                        return True
                customer = data.get("customer") if isinstance(data.get("customer"), dict) else {}
                subscription.customer_code = (
                    str(customer.get("customer_code") or subscription.customer_code or "")
                    or None
                )
                subscription.subscription_code = (
                    str(event_subscription_code or subscription.subscription_code or "")
                    or None
                )
                plan_data = (
                    data.get("plan")
                    if isinstance(data.get("plan"), dict)
                    else subscription_data.get("plan")
                    if isinstance(subscription_data.get("plan"), dict)
                    else {}
                )
                subscription.plan_code = (
                    str(plan_data.get("plan_code") or subscription.plan_code or "")
                    or None
                )
                email_token = data.get("email_token")
                if email_token:
                    subscription.email_token_encrypted = _encrypt_token(settings, str(email_token))
                next_date = data.get("next_payment_date")
                if next_date:
                    try:
                        subscription.next_payment_date = datetime.fromisoformat(
                            str(next_date).replace("Z", "+00:00")
                        )
                        subscription.current_period_end = subscription.next_payment_date
                    except ValueError:
                        pass
                if subscription.status == "active" and subscription.cancel_at_period_end:
                    subscription.status = "canceling"
                linked_payment = (
                    db.query(BillingPayment)
                    .filter(
                        BillingPayment.household_id == subscription.household_id,
                        BillingPayment.status.in_(["pending", "success"]),
                    )
                    .order_by(BillingPayment.created_at.desc())
                    .first()
                )
                if (
                    linked_payment is not None
                    and linked_payment.subscription_code is None
                    and subscription.subscription_code
                ):
                    linked_payment.subscription_code = subscription.subscription_code
                    db.add(linked_payment)
                successful_query = db.query(BillingPayment).filter(
                    BillingPayment.household_id == subscription.household_id,
                    BillingPayment.status == "success",
                )
                if subscription.subscription_code:
                    successful_query = successful_query.filter(
                        BillingPayment.subscription_code == subscription.subscription_code
                    )
                successful_payment = (
                    successful_query.first() if subscription.subscription_code else None
                )
                if household and successful_payment is not None:
                    household.plan = (
                        "pilot" if subscription.status == "past_due" else "family"
                    )
                    household.billing_status = subscription.status
                    db.add(household)
            elif event_type in {"invoice.payment_failed"}:
                if subscription.status in {"canceled", "expired"}:
                    event.status = "ignored"
                    db.add(event)
                    return True
                subscription.status = "past_due"
                if household:
                    household.plan = "pilot"
                    household.billing_status = "past_due"
                    db.add(household)
            elif event_type == "subscription.not_renew":
                if subscription.status in {"canceled", "expired"}:
                    event.status = "ignored"
                    db.add(event)
                    return True
                subscription.status = "canceling"
                subscription.cancel_at_period_end = True
                if household:
                    household.billing_status = "canceling"
                    db.add(household)
            elif event_type == "subscription.disable":
                subscription.status = "canceled"
                subscription.cancel_at_period_end = False
                if household:
                    household.plan = "pilot"
                    household.billing_status = "canceled"
                    db.add(household)
            elif event_type in {"charge.dispute.create", "refund.processed"}:
                subscription.status = "canceled"
                subscription.cancel_at_period_end = False
                payment = (
                    db.query(BillingPayment)
                    .filter(BillingPayment.reference == reference)
                    .with_for_update()
                    .first()
                )
                if payment is not None:
                    payment.status = "reversed"
                    db.add(payment)
                if household:
                    household.plan = "pilot"
                    household.billing_status = (
                        "disputed" if event_type == "charge.dispute.create" else "refunded"
                    )
                    db.add(household)
            db.add(subscription)
            if household:
                write_audit(
                    db,
                    household_id=household.id,
                    user_id=None,
                    action="provider_event",
                    entity_type="billing_subscription",
                    entity_id=subscription.id,
                    detail={"provider": "paystack", "event": event_type},
                )
        elif event_type in {"charge.dispute.create", "refund.processed"}:
            payment = (
                db.query(BillingPayment)
                .filter(BillingPayment.reference == reference)
                .with_for_update()
                .first()
            )
            if payment is not None:
                payment.status = "reversed"
                household = db.get(Household, payment.household_id)
                current_subscription = (
                    db.query(BillingSubscription)
                    .filter(BillingSubscription.household_id == payment.household_id)
                    .with_for_update()
                    .first()
                )
                payment_subscription_code = payment.subscription_code or subscription_code
                stale_subscription_event = (
                    current_subscription is not None
                    and current_subscription.subscription_code is not None
                    and payment_subscription_code is not None
                    and current_subscription.subscription_code
                    != str(payment_subscription_code)
                )
                if household and not stale_subscription_event:
                    household.plan = "pilot"
                    household.billing_status = (
                        "disputed"
                        if event_type == "charge.dispute.create"
                        else "refunded"
                    )
                    db.add(household)
                    if current_subscription is not None:
                        current_subscription.status = "canceled"
                        current_subscription.cancel_at_period_end = False
                        db.add(current_subscription)
                db.add(payment)
                write_audit(
                    db,
                    household_id=payment.household_id,
                    user_id=None,
                    action="payment_reversed",
                    entity_type="billing_payment",
                    entity_id=payment.id,
                    detail={"provider": "paystack", "event": event_type},
                )
            else:
                event.status = "ignored"
        elif event_type == "subscription.create":
            event.status = "ignored"
        else:
            event.status = "ignored"

    if event.status == "processing":
        event.status = "processed"
    db.add(event)
    return True


def cancel_paystack_subscription(
    db: Session,
    household: Household,
    user: User,
    settings: Settings,
) -> BillingSubscription:
    if not settings.paystack_credentials_configured:
        raise ValueError("Paystack billing is not configured.")
    subscription = (
        db.query(BillingSubscription)
        .filter(BillingSubscription.household_id == household.id)
        .with_for_update()
        .first()
    )
    if (
        subscription is None
        or not subscription.subscription_code
        or subscription.status not in {"active", "past_due"}
    ):
        raise ValueError("No active Paystack subscription is linked to this household.")
    token = _decrypt_token(settings, subscription.email_token_encrypted)
    try:
        response = httpx.post(
            "https://api.paystack.co/subscription/disable",
            headers={"Authorization": f"Bearer {settings.paystack_secret_key}"},
            json={"code": subscription.subscription_code, "token": token},
            timeout=20.0,
        )
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict) or body.get("status") is not True:
            raise ValueError("Paystack did not accept the cancellation request.")
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise ValueError("Could not cancel the Paystack subscription.") from exc

    subscription.status = "canceling"
    subscription.cancel_at_period_end = True
    household.billing_status = "canceling"
    db.add(subscription)
    db.add(household)
    write_audit(
        db,
        household_id=household.id,
        user_id=user.id,
        action="cancel_requested",
        entity_type="billing_subscription",
        entity_id=subscription.id,
        detail={"provider": "paystack", "subscription_code": subscription.subscription_code},
    )
    db.flush()
    return subscription


PAID_PLANS_ENABLED = False


def change_plan(
    db: Session,
    household: Household,
    *,
    user_id: UUID,
    plan: str,
) -> Household:
    if plan not in PLANS:
        raise ValueError("Unknown plan.")
    if plan != "pilot" and not PAID_PLANS_ENABLED:
        raise ValueError(
            "Paid plans are unavailable through direct plan changes. "
            "Use verified Paystack checkout."
        )
    household.plan = plan
    household.billing_status = "active"
    db.add(household)
    write_audit(
        db,
        household_id=household.id,
        user_id=user_id,
        action="update",
        entity_type="billing",
        entity_id=household.id,
        detail={"plan": plan},
    )
    db.flush()
    return household
