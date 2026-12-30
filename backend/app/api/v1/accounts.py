from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, get_household_context
from app.models.account import Account
from app.models.business import Business
from app.models.member import HouseholdMember
from app.models.transaction import Transaction
from app.schemas.account import AccountCreate, AccountOut, AccountUpdate
from app.services.balances import snapshot_balance
from app.services.currencies import CurrencyError, validate_currency
from app.services.finance_access import account_visibility
from app.services.audit import write_audit

router = APIRouter(prefix="/accounts", tags=["accounts"])
ACCOUNT_TYPES = {"bank", "savings", "cash", "wallet", "investment", "business", "credit", "other"}


def _accounts(db: Session, household_id: UUID):
    return db.query(Account).filter(
        Account.household_id == household_id,
        Account.deleted_at.is_(None),
    )


def _visible_accounts(db: Session, ctx: HouseholdContext):
    return account_visibility(_accounts(db, ctx.household.id), Account, ctx)


@router.get("", response_model=list[AccountOut])
def list_accounts(
    view: str | None = Query(default=None, pattern="^(household|personal)$"),
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    query = _visible_accounts(db, ctx)
    if view == "household":
        query = query.filter(Account.access_scope == "shared")
    elif view == "personal":
        query = query.filter(
            Account.access_scope == "personal",
            Account.owner_member_id == ctx.member.id,
        )
    return query.order_by(Account.created_at).all()


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    if ctx.role == "member":
        if payload.access_scope != "personal" or payload.owner_member_id != ctx.member.id:
            raise HTTPException(
                status_code=403,
                detail="Members may create only their own personal accounts.",
            )
        if (
            payload.is_protected
            or payload.is_emergency
            or not payload.include_in_safe_to_spend
            or not payload.include_in_net_worth
        ):
            raise HTTPException(
                status_code=403,
                detail="Only owners and partners can change household balance calculation flags.",
            )
    elif ctx.role not in {"owner", "partner"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")
    if payload.type not in ACCOUNT_TYPES:
        raise HTTPException(status_code=400, detail="Invalid account type.")
    if payload.business_id and payload.access_scope != "shared":
        raise HTTPException(
            status_code=422,
            detail="Business-linked accounts must use shared household visibility.",
        )
    if payload.type == "business" and payload.access_scope != "shared":
        raise HTTPException(
            status_code=422,
            detail="Business cash accounts must use shared household visibility.",
        )
    if payload.business_id:
        business = (
            db.query(Business)
            .filter(
                Business.id == payload.business_id,
                Business.household_id == ctx.household.id,
                Business.deleted_at.is_(None),
            )
            .first()
        )
        if business is None:
            raise HTTPException(status_code=404, detail="Business not found in this household.")
    if payload.access_scope == "personal":
        owner = db.query(HouseholdMember).filter(
            HouseholdMember.id == payload.owner_member_id,
            HouseholdMember.household_id == ctx.household.id,
            HouseholdMember.deleted_at.is_(None),
        ).first()
        if owner is None:
            raise HTTPException(
                status_code=404,
                detail="Personal account owner not found in this household.",
            )
    try:
        currency = validate_currency(payload.currency or ctx.household.base_currency)
    except CurrencyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    opening = Decimal(payload.current_balance)
    include_sts = (
        False
        if payload.type == "business" or payload.business_id is not None
        else payload.include_in_safe_to_spend
    )
    account = Account(
        household_id=ctx.household.id, name=payload.name, type=payload.type,
        currency=currency, institution=payload.institution,
        owner_member_id=payload.owner_member_id, access_scope=payload.access_scope,
        business_id=payload.business_id, current_balance=opening, available_balance=opening,
        is_protected=payload.is_protected, is_emergency=payload.is_emergency,
        include_in_safe_to_spend=include_sts, include_in_net_worth=payload.include_in_net_worth,
        status="active",
    )
    db.add(account)
    db.flush()
    snapshot_balance(db, account)
    db.commit()
    db.refresh(account)
    return account


@router.get("/{account_id}", response_model=AccountOut)
def get_account(
    account_id: UUID,
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    account = _visible_accounts(db, ctx).filter(Account.id == account_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return account


@router.patch("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: UUID,
    payload: AccountUpdate,
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    account = _accounts(db, ctx.household.id).filter(Account.id == account_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    if ctx.role == "member":
        if account.access_scope != "personal" or account.owner_member_id != ctx.member.id:
            raise HTTPException(
                status_code=403,
                detail="Members may update only their own personal accounts.",
            )
        updates = payload.model_dump(exclude_unset=True)
        if set(updates) - {"name", "institution"}:
            raise HTTPException(
                status_code=403,
                detail="Only account name and institution can be changed by a member.",
            )
    elif ctx.role not in {"owner", "partner"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")
    else:
        updates = payload.model_dump(exclude_unset=True)
    if account.type == "business" or account.business_id is not None:
        updates["include_in_safe_to_spend"] = False
    for key, value in updates.items():
        setattr(account, key, value)
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    account_id: UUID,
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    account = _visible_accounts(db, ctx).filter(Account.id == account_id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    if ctx.role == "member":
        if account.access_scope != "personal" or account.owner_member_id != ctx.member.id:
            raise HTTPException(status_code=403, detail="Members may only delete their own personal accounts.")
    elif ctx.role not in {"owner", "partner"}:
        raise HTTPException(status_code=403, detail="Insufficient permissions.")

    linked = db.query(Transaction.id).filter(
        Transaction.household_id == ctx.household.id,
        Transaction.deleted_at.is_(None),
        (Transaction.account_id == account.id) | (Transaction.counterparty_account_id == account.id),
    ).first()
    if linked:
        raise HTTPException(
            status_code=409,
            detail="This account has transaction history. Delete or reassign its transactions before deleting the account.",
        )
    if Decimal(str(account.current_balance or 0)) != Decimal("0.00"):
        raise HTTPException(
            status_code=409,
            detail="This account has a non-zero balance. Bring the balance to zero before deleting it.",
        )
    account.deleted_at = datetime.now(UTC)
    account.status = "closed"
    db.add(account)
    db.commit()
    return None


@router.post("/{account_id}/delete-unused", status_code=status.HTTP_204_NO_CONTENT)
def delete_unused_account(
    account_id: UUID,
    ctx: HouseholdContext = Depends(get_household_context),
    db: Session = Depends(get_db),
):
    """Remove an account created in error, only when it has never had transactions.

    This is intentionally separate from ordinary account deletion because it
    clears an opening balance. The operation is owner/partner-only and audited.
    """
    if ctx.role not in {"owner", "partner"}:
        raise HTTPException(status_code=403, detail="Only household owners and partners may remove an unused account.")

    account = _visible_accounts(db, ctx).filter(Account.id == account_id).with_for_update().first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")

    linked_history = db.query(Transaction.id).filter(
        Transaction.household_id == ctx.household.id,
        (Transaction.account_id == account.id) | (Transaction.counterparty_account_id == account.id),
    ).first()
    if linked_history:
        raise HTTPException(
            status_code=409,
            detail="This account has transaction history and cannot be removed using this action. Close or reconcile the account instead.",
        )

    previous_balance = Decimal(str(account.current_balance or 0))
    previous_available_balance = Decimal(str(account.available_balance or 0))
    write_audit(
        db,
        household_id=ctx.household.id,
        user_id=ctx.user.id,
        action="delete_unused_opening_balance_account",
        entity_type="account",
        entity_id=account.id,
        detail={
            "account_name": account.name,
            "currency": account.currency,
            "previous_opening_balance": str(previous_balance),
            "previous_available_balance": str(previous_available_balance),
            "reason": "owner_confirmed_unused_account_created_in_error",
        },
    )
    account.current_balance = Decimal("0.00")
    account.available_balance = Decimal("0.00")
    account.deleted_at = datetime.now(UTC)
    account.status = "closed"
    snapshot_balance(db, account)
    db.add(account)

    # Refresh household-level financial intelligence so the removed account no
    # longer contributes to cash, net worth, Safe to Spend, or forecast views.
    from app.services.financial_intelligence import run_financial_intelligence
    from app.services.notifications import sync_notifications_from_alerts

    run_financial_intelligence(db, ctx.household, include_forecast=True)
    sync_notifications_from_alerts(db, ctx.household.id)
    db.commit()
    return None
