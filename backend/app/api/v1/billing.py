from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.core.config import get_settings
from app.models.billing import BillingSubscription
from app.schemas.public import BillingChange, BillingCheckoutOut, BillingOut
from app.services.billing import (
    billing_snapshot,
    cancel_paystack_subscription,
    change_plan,
    process_paystack_event,
    start_paystack_checkout,
    verify_paystack_payment,
    verify_paystack_signature,
    verify_paystack_webhook_signature,
)

router = APIRouter(prefix="/billing", tags=["billing"])


@router.get("", response_model=BillingOut)
def get_billing(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    snapshot = billing_snapshot(ctx.household, db)
    snapshot["checkout_available"] = get_settings().paystack_checkout_enabled
    return snapshot


@router.post("/plan", response_model=BillingOut)
def post_billing_plan(
    payload: BillingChange,
    ctx: HouseholdContext = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    if payload.plan == "pilot":
        active_subscription = (
            db.query(BillingSubscription)
            .filter(
                BillingSubscription.household_id == ctx.household.id,
                BillingSubscription.status.in_(["active", "past_due", "canceling"]),
            )
            .first()
        )
        if active_subscription is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Cancel the Paystack subscription through the billing endpoint "
                    "before changing plan access."
                ),
            )
    try:
        change_plan(db, ctx.household, user_id=ctx.user.id, plan=payload.plan)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(ctx.household)
    snapshot = billing_snapshot(ctx.household, db)
    snapshot["checkout_available"] = get_settings().paystack_checkout_enabled
    return snapshot


@router.post("/checkout", response_model=BillingCheckoutOut, status_code=201)
def create_checkout(
    ctx: HouseholdContext = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    try:
        payment = start_paystack_checkout(db, ctx.household, ctx.user, get_settings())
        db.commit()
        db.refresh(payment)
    except ValueError as exc:
        db.commit()
        detail = str(exc)
        error_status = (
            409
            if "already has a Family subscription" in detail
            else 422
            if "uses another base currency" in detail
            else 503
        )
        raise HTTPException(status_code=error_status, detail=detail) from exc
    return BillingCheckoutOut(
        reference=payment.reference,
        authorization_url=payment.authorization_url,
        amount=str(payment.amount),
        currency=payment.currency,
        status=payment.status,
    )


@router.get("/verify/{reference}", response_model=BillingCheckoutOut)
def verify_checkout(
    reference: str,
    ctx: HouseholdContext = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    try:
        payment = verify_paystack_payment(
            db, ctx.household, ctx.user, reference, get_settings()
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(payment)
    return BillingCheckoutOut(
        reference=payment.reference,
        authorization_url=payment.authorization_url,
        amount=str(payment.amount),
        currency=payment.currency,
        status=payment.status,
    )


@router.post("/cancel", response_model=BillingOut)
def cancel_subscription(
    ctx: HouseholdContext = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    try:
        cancel_paystack_subscription(db, ctx.household, ctx.user, get_settings())
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(ctx.household)
    snapshot = billing_snapshot(ctx.household, db)
    snapshot["checkout_available"] = get_settings().paystack_checkout_enabled
    return snapshot


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def billing_webhook(
    request: Request,
    db: Session = Depends(get_db),
) -> Any:
    """Verify Paystack's raw-body signature and process lifecycle events idempotently."""
    settings = get_settings()
    if not settings.paystack_billing_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Paystack billing webhook is not configured.",
        )
    raw_body = await request.body()
    if len(raw_body) > 1_048_576:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Paystack webhook payload is too large.",
        )
    modern_signature = request.headers.get("paystack-signature", "")
    legacy_signature = request.headers.get("x-paystack-signature", "")
    if modern_signature:
        valid_signature = verify_paystack_webhook_signature(
            raw_body,
            modern_signature,
            [
                settings.paystack_webhook_secret,
                settings.paystack_webhook_secret_previous,
            ],
        )
    else:
        valid_signature = verify_paystack_signature(
            raw_body, legacy_signature, settings.paystack_secret_key
        )
    if not valid_signature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Paystack signature.",
        )
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook JSON.",
        ) from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload.",
        )
    try:
        processed = process_paystack_event(db, payload, raw_body, settings)
        db.commit()
        if processed is None:
            # A signed charge can arrive before its subscription.create event.
            # Keep the event pending and ask Paystack to retry instead of losing it.
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "retry",
                    "detail": "Subscription linkage is not available yet; retry this webhook.",
                },
            )
    except IntegrityError:
        db.rollback()
        # A concurrent delivery may have inserted the event or payment first.
        # Retry rather than acknowledging a race whose committed state is not yet known.
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "retry",
                "detail": "Webhook event is being reconciled; retry shortly.",
            },
        )
    except Exception:
        db.rollback()
        raise
    return {"status": "accepted", "duplicate": not processed}
