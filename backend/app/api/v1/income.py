from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.api.v1.transactions import _visible_account, _visible_transaction, create_transaction
from app.models.income import IncomeSource
from app.models.member import HouseholdMember
from app.models.transaction import Transaction
from app.money import quantize_money
from app.schemas.income import IncomeCreate, IncomeSourceCreate, IncomeSourceOut
from app.schemas.transaction import TransactionCreate, TransactionOut
from app.services.audit import write_audit
from app.services.balances import apply_transaction_effect
from app.services.idempotency import claim_idempotency, complete_idempotency

router = APIRouter(tags=["income"])


@router.get("/income/sources", response_model=list[IncomeSourceOut])
def list_income_sources(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    return (
        db.query(IncomeSource)
        .filter(IncomeSource.household_id == ctx.household.id, IncomeSource.deleted_at.is_(None))
        .order_by(IncomeSource.created_at)
        .all()
    )


@router.get("/income/sources/summary")
def get_income_source_summary(
    period_start: date | None = Query(default=None),
    period_end: date | None = Query(default=None),
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    """Compare recurring income expectations with actual ledger receipts by source."""
    end = period_end or date.today()
    start = period_start or end.replace(day=1)
    if start > end:
        raise HTTPException(status_code=400, detail="period_start must be on or before period_end.")
    if (end - start).days > 366:
        raise HTTPException(status_code=400, detail="Reporting periods cannot exceed 367 days.")

    sources = (
        db.query(IncomeSource)
        .filter(
            IncomeSource.household_id == ctx.household.id,
            IncomeSource.deleted_at.is_(None),
        )
        .order_by(IncomeSource.name)
        .all()
    )
    transactions = (
        db.query(Transaction)
        .filter(
            Transaction.household_id == ctx.household.id,
            Transaction.type == "income",
            Transaction.status.in_(["cleared", "reconciled"]),
            Transaction.deleted_at.is_(None),
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .all()
    )
    period_days = Decimal((end - start).days + 1)
    average_month_days = Decimal("30.436875")
    actual_by_source: dict[str, Decimal] = {}
    for transaction in transactions:
        key = str(transaction.income_source_id) if transaction.income_source_id else "unassigned"
        actual_by_source[key] = (
            actual_by_source.get(key, Decimal("0.00"))
            + Decimal(str(transaction.amount))
        )

    monthly_factor = {
        "daily": Decimal(365) / Decimal(12),
        "weekly": Decimal(52) / Decimal(12),
        "biweekly": Decimal(26) / Decimal(12),
        "fortnightly": Decimal(26) / Decimal(12),
        "semi_monthly": Decimal(2),
        "twice_monthly": Decimal(2),
        "monthly": Decimal(1),
        "quarterly": Decimal(1) / Decimal(3),
        "semiannual": Decimal(1) / Decimal(6),
        "semi_annually": Decimal(1) / Decimal(6),
        "annual": Decimal(1) / Decimal(12),
        "annually": Decimal(1) / Decimal(12),
        "yearly": Decimal(1) / Decimal(12),
        "one_off": Decimal(0),
        "one_time": Decimal(0),
        "one-time": Decimal(0),
        "once": Decimal(0),
    }
    items = []
    for source in sources:
        expected_monthly = quantize_money(
            Decimal(str(source.expected_amount))
            * monthly_factor.get(source.frequency.lower(), Decimal(0))
        )
        expected_period = quantize_money(expected_monthly * period_days / average_month_days)
        if source.frequency.lower() in {"one_off", "one_time", "one-time", "once"}:
            expected_period = (
                quantize_money(Decimal(str(source.expected_amount)))
                if source.is_active
                and source.next_expected_date is not None
                and start <= source.next_expected_date <= end
                else Decimal("0.00")
            )
        elif not source.is_active:
            expected_period = Decimal("0.00")
        actual = quantize_money(actual_by_source.pop(str(source.id), Decimal("0.00")))
        items.append({
            "source_id": str(source.id),
            "name": source.name,
            "type": source.type,
            "frequency": source.frequency,
            "active": source.is_active,
            "expected_monthly": str(expected_monthly),
            "expected_period": str(expected_period),
            "actual_received": str(actual),
            "currency": ctx.household.base_currency,
        })
    unassigned = quantize_money(
        sum(actual_by_source.values(), Decimal("0.00"))
    )
    expected_total = quantize_money(
        sum(
            (
                Decimal(item["expected_monthly"])
                for item in items
                if item["active"]
            ),
            Decimal("0.00"),
        )
    )
    expected_period_total = quantize_money(
        sum(
            (Decimal(item["expected_period"]) for item in items if item["active"]),
            Decimal("0.00"),
        )
    )
    actual_total = quantize_money(
        sum(
            (Decimal(item["actual_received"]) for item in items),
            unassigned,
        )
    )
    return {
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "currency": ctx.household.base_currency,
        "expected_monthly_total": str(expected_total),
        "expected_period_total": str(expected_period_total),
        "actual_received_total": str(actual_total),
        "unassigned_income": str(unassigned),
        "sources": items,
        "note": (
            "Expected monthly values normalise recurring source frequency; expected period values "
            "prorate that run-rate over the selected dates (one-off sources use their due date). "
            "Actual received includes cleared or reconciled household income transactions only; "
            "business revenue remains in business books."
        ),
    }


@router.post("/income/sources", response_model=IncomeSourceOut, status_code=status.HTTP_201_CREATED)
def create_income_source(
    payload: IncomeSourceCreate,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
):
    idempotency_record, replay_body, replay_status = claim_idempotency(
        db,
        household_id=ctx.household.id,
        user_id=ctx.user.id,
        key=idempotency_key,
        method="POST",
        path="/api/v1/income/sources",
        payload=payload.model_dump(mode="json"),
    )
    if replay_body is not None:
        return JSONResponse(
            status_code=replay_status or status.HTTP_201_CREATED,
            content=replay_body,
            headers={"Idempotency-Replayed": "true"},
        )
    if payload.member_id:
        member = (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.id == payload.member_id,
                HouseholdMember.household_id == ctx.household.id,
                HouseholdMember.deleted_at.is_(None),
            )
            .first()
        )
        if member is None:
            raise HTTPException(status_code=404, detail="Member not found in this household.")
    source = IncomeSource(
        household_id=ctx.household.id,
        member_id=payload.member_id,
        name=payload.name,
        type=payload.type,
        expected_amount=payload.expected_amount,
        frequency=payload.frequency,
        next_expected_date=payload.next_expected_date,
        is_active=payload.is_active,
    )
    db.add(source)
    db.flush()
    complete_idempotency(
        idempotency_record,
        status_code=status.HTTP_201_CREATED,
        response_body=IncomeSourceOut.model_validate(source).model_dump(mode="json"),
    )
    db.commit()
    db.refresh(source)
    return source


@router.delete("/income/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_income_source(
    source_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    source = (
        db.query(IncomeSource)
        .filter(
            IncomeSource.id == source_id,
            IncomeSource.household_id == ctx.household.id,
            IncomeSource.deleted_at.is_(None),
        )
        .first()
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Income source not found.")
    # Keep historical transactions linked to their original source for audit/history.
    # Soft deletion removes it from active source pickers without destroying history.
    source.is_active = False
    source.deleted_at = datetime.now(UTC)
    db.add(source)
    write_audit(
        db,
        household_id=ctx.household.id,
        user_id=ctx.user.id,
        action="delete",
        entity_type="income_source",
        entity_id=source.id,
        detail={"name": source.name},
    )
    db.commit()
    return None


@router.get("/income", response_model=list[TransactionOut])
def list_income(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    return (
        db.query(Transaction)
        .filter(
            Transaction.household_id == ctx.household.id,
            Transaction.type == "income",
            Transaction.deleted_at.is_(None),
        )
        .order_by(Transaction.date.desc(), Transaction.created_at.desc())
        .all()
    )


@router.post("/income", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def record_income(
    payload: IncomeCreate,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
):
    return create_transaction(
        TransactionCreate(
            account_id=payload.account_id,
            amount=payload.amount,
            type="income",
            date=payload.date,
            currency=ctx.household.base_currency,
            member_id=payload.member_id,
            category_id=payload.category_id,
            description=payload.description,
            income_source_id=payload.income_source_id,
            status=payload.status,
        ),
        ctx,
        db,
        idempotency_key=idempotency_key,
    )


@router.delete("/income/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_income(
    transaction_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    transaction = _visible_transaction(db, ctx, transaction_id)
    if transaction.type != "income":
        raise HTTPException(status_code=404, detail="Income entry not found.")
    account = _visible_account(db, ctx, transaction.account_id)
    counterparty = None
    if transaction.counterparty_account_id:
        counterparty = _visible_account(db, ctx, transaction.counterparty_account_id)
    if transaction.status in {"pending", "cleared", "reconciled"}:
        apply_transaction_effect(
            db,
            account=account,
            counterparty=counterparty,
            tx_type=transaction.type,
            amount=transaction.amount,
            status=transaction.status,
            reverse=True,
            counterparty_amount=transaction.counterparty_amount,
        )
    transaction.deleted_at = datetime.now(UTC)
    db.add(transaction)
    db.flush()
    from app.services.budgets import evaluate_budget_alerts
    evaluate_budget_alerts(db, ctx.household.id)
    if transaction.access_scope == "shared":
        from app.services.automation import run_income_recognized_chain
        run_income_recognized_chain(db, ctx.household)
    write_audit(
        db,
        household_id=ctx.household.id,
        user_id=ctx.user.id,
        action="delete",
        entity_type="transaction",
        entity_id=transaction.id,
        detail={"type": transaction.type, "amount": str(transaction.amount)},
    )
    db.commit()
    return None
