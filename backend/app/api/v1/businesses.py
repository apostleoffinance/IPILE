from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.api.v1.transactions import create_transaction
from app.models.business import Business, BusinessEmployee
from app.schemas.business import (
    BusinessCreate,
    BusinessEmployeeCreate,
    BusinessEmployeeOut,
    BusinessOut,
    BusinessPnLOut,
    BusinessTxCreate,
)
from app.schemas.transaction import TransactionCreate
from app.services.balances import apply_transaction_effect
from app.services.audit import write_audit
from app.services.business_engine import BUSINESS_STATUSES, BUSINESS_TX_TYPES
from app.services.business_reporting import (
    business_cash_flow,
    consolidated_business_report,
    reporting_period,
)
from app.services.businesses import (
    business_pnl,
    ensure_business_account,
    get_account,
    record_business_tx,
    serialize_business,
    serialize_employee,
    serialize_pnl,
)

router = APIRouter(prefix="/businesses", tags=["businesses"])


def _active(db: Session, household_id: UUID):
    return db.query(Business).filter(
        Business.household_id == household_id,
        Business.deleted_at.is_(None),
    )


def _get(db: Session, household_id: UUID, business_id: UUID) -> Business:
    row = _active(db, household_id).filter(Business.id == business_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Business not found.")
    return row


@router.get("", response_model=list[BusinessOut])
def list_businesses(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    rows = _active(db, ctx.household.id).order_by(Business.name)
    return [serialize_business(db, row) for row in rows]


@router.post("", response_model=BusinessOut, status_code=status.HTTP_201_CREATED)
def create_business(
    payload: BusinessCreate,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    selected_account = None
    if payload.account_id:
        selected_account = get_account(db, ctx.household.id, payload.account_id)
        if (
            selected_account.type != "business"
            or selected_account.business_id is not None
            or selected_account.access_scope != "shared"
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Select an unassigned business account; household accounts "
                    "cannot be converted into business cash."
                ),
            )
    business = Business(
        household_id=ctx.household.id,
        name=payload.name,
        type=payload.type,
        account_id=payload.account_id,
        status="active",
    )
    db.add(business)
    db.flush()
    account = ensure_business_account(db, business)
    account.business_id = business.id
    account.include_in_safe_to_spend = False
    db.add(account)
    write_audit(
        db, household_id=ctx.household.id, user_id=ctx.user.id,
        action="create", entity_type="business", entity_id=business.id,
        detail={"name": business.name, "type": business.type},
    )
    db.commit()
    db.refresh(business)
    return serialize_business(db, business)


@router.get("/reports/consolidated")
def get_consolidated_business_report(
    period_start: date | None = Query(default=None),
    period_end: date | None = Query(default=None),
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    try:
        start, end = reporting_period(period_start, period_end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    businesses = _active(db, ctx.household.id).order_by(Business.name).all()
    result = consolidated_business_report(
        db, ctx.household.id, businesses, period_start=start, period_end=end
    )
    result["currency"] = ctx.household.base_currency
    result["totals"]["currency"] = ctx.household.base_currency
    return result


@router.get("/{business_id}", response_model=BusinessOut)
def get_business(
    business_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    return serialize_business(db, _get(db, ctx.household.id, business_id))


@router.get("/{business_id}/pnl", response_model=BusinessPnLOut)
def get_pnl(
    business_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    return serialize_pnl(business_pnl(db, _get(db, ctx.household.id, business_id)))


@router.get("/{business_id}/cash-flow")
def get_business_cash_flow(
    business_id: UUID,
    period_start: date | None = Query(default=None),
    period_end: date | None = Query(default=None),
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    try:
        start, end = reporting_period(period_start, period_end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    business = _get(db, ctx.household.id, business_id)
    result = business_cash_flow(db, business, period_start=start, period_end=end)
    result["currency"] = ctx.household.base_currency
    return result


@router.post(
    "/{business_id}/employees",
    response_model=BusinessEmployeeOut,
    status_code=status.HTTP_201_CREATED,
)
def add_employee(
    business_id: UUID,
    payload: BusinessEmployeeCreate,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    business = _get(db, ctx.household.id, business_id)
    row = BusinessEmployee(
        household_id=ctx.household.id,
        business_id=business.id,
        name=payload.name,
        role=payload.role,
        compensation=payload.compensation,
        status="active",
    )
    db.add(row)
    db.flush()
    write_audit(
        db, household_id=ctx.household.id, user_id=ctx.user.id,
        action="create", entity_type="business_employee", entity_id=row.id,
        detail={"business_id": str(business.id), "role": row.role},
    )
    db.commit()
    db.refresh(row)
    return serialize_employee(row)


@router.post("/{business_id}/transactions", response_model=BusinessOut)
def post_transaction(
    business_id: UUID,
    payload: BusinessTxCreate,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    if payload.type not in BUSINESS_TX_TYPES:
        raise HTTPException(status_code=400, detail="Invalid business transaction type.")
    business = _get(db, ctx.household.id, business_id)
    selected_account = (
        get_account(db, ctx.household.id, payload.account_id)
        if payload.account_id
        else None
    )
    if (
        selected_account is not None
        and selected_account.access_scope == "personal"
        and selected_account.owner_member_id != ctx.member.id
    ):
        raise HTTPException(status_code=404, detail="Account not found.")
    if selected_account is not None and selected_account.currency != ctx.household.base_currency:
        raise HTTPException(
            status_code=422,
            detail="Business transactions must use a household-currency business account.",
        )
    if payload.employee_id:
        employee = (
            db.query(BusinessEmployee)
            .filter(
                BusinessEmployee.id == payload.employee_id,
                BusinessEmployee.business_id == business.id,
                BusinessEmployee.household_id == ctx.household.id,
                BusinessEmployee.deleted_at.is_(None),
            )
            .first()
        )
        if employee is None:
            raise HTTPException(status_code=404, detail="Business employee not found.")
    if business.status not in BUSINESS_STATUSES:
        raise HTTPException(status_code=400, detail="Business is not active.")
    vault = ensure_business_account(db, business)
    vault.business_id = business.id
    if vault.type == "business":
        vault.include_in_safe_to_spend = False
    household_tx_id = None
    when = payload.date or date.today()
    amount = Decimal(str(payload.amount))

    if payload.type == "capital_contribution":
        if payload.account_id is None:
            raise HTTPException(
                status_code=400,
                detail="Capital contribution needs a household account.",
            )
        source = get_account(db, ctx.household.id, payload.account_id)
        if source.currency != ctx.household.base_currency:
            raise HTTPException(
                status_code=422,
                detail="Business capital contributions must use a household-currency account.",
            )
        if (
            source.id == vault.id
            or source.type == "business"
            or source.business_id is not None
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Capital must come from a household-owned account, "
                    "not another business account."
                ),
            )
        household_tx = create_transaction(
            TransactionCreate(
                account_id=source.id,
                counterparty_account_id=vault.id,
                amount=payload.amount,
                type="capital_contribution",
                date=when,
                description=payload.description or f"Capital into {business.name}",
                business_id=business.id,
                status="cleared",
            ),
            ctx,
            db,
        )
        household_tx_id = household_tx.id
    elif payload.type == "withdrawal":
        if payload.account_id is None:
            raise HTTPException(status_code=400, detail="Withdrawal needs a household account.")
        destination = get_account(db, ctx.household.id, payload.account_id)
        if destination.currency != ctx.household.base_currency:
            raise HTTPException(
                status_code=422,
                detail="Business withdrawals must use a household-currency account.",
            )
        if (
            destination.id == vault.id
            or destination.type == "business"
            or destination.business_id is not None
        ):
            raise HTTPException(
                status_code=400,
                detail="Withdraw to a household-owned account, not another business account.",
            )
        household_tx = create_transaction(
            TransactionCreate(
                account_id=destination.id,
                counterparty_account_id=vault.id,
                amount=payload.amount,
                type="withdrawal",
                date=when,
                description=payload.description or f"Withdrawal from {business.name}",
                business_id=business.id,
                status="cleared",
            ),
            ctx,
            db,
        )
        household_tx_id = household_tx.id
    elif payload.type == "revenue":
        if (
            selected_account is not None
            and (
                selected_account.business_id != business.id
                or selected_account.access_scope != "shared"
            )
        ):
            raise HTTPException(
                status_code=422,
                detail="Revenue must be recorded against an account linked to this business.",
            )
        apply_transaction_effect(
            db,
            account=selected_account or vault,
            counterparty=None,
            tx_type="income",
            amount=amount,
            status="cleared",
        )
    else:
        if (
            selected_account is not None
            and (
                selected_account.business_id != business.id
                or selected_account.access_scope != "shared"
            )
        ):
            raise HTTPException(
                status_code=422,
                detail="Business expenses and payroll must use an account linked to this business.",
            )
        apply_transaction_effect(
            db,
            account=selected_account or vault,
            counterparty=None,
            tx_type="expense",
            amount=amount,
            status="cleared",
        )

    business_tx = record_business_tx(
        db,
        business,
        tx_type=payload.type,
        amount=amount,
        when=when,
        account_id=payload.account_id or vault.id,
        employee_id=payload.employee_id,
        description=payload.description,
        household_transaction_id=household_tx_id,
    )
    db.flush()
    write_audit(
        db, household_id=ctx.household.id, user_id=ctx.user.id,
        action="create", entity_type="business_transaction", entity_id=business_tx.id,
        detail={
            "business_id": str(business.id), "type": payload.type,
            "amount": str(amount), "date": when.isoformat(),
        },
    )
    db.commit()
    db.refresh(business)
    return serialize_business(db, business)
