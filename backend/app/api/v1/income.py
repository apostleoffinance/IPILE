from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.api.v1.transactions import _visible_account, _visible_transaction, create_transaction
from app.models.income import IncomeSource
from app.models.member import HouseholdMember
from app.models.transaction import Transaction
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
    source.deleted_at = datetime.now(timezone.utc)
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
    if payload.income_source_id:
        source = (
            db.query(IncomeSource)
            .filter(
                IncomeSource.id == payload.income_source_id,
                IncomeSource.household_id == ctx.household.id,
                IncomeSource.deleted_at.is_(None),
            )
            .first()
        )
        if source is None:
            raise HTTPException(status_code=404, detail="Income source not found.")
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
    transaction.deleted_at = datetime.now(timezone.utc)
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
