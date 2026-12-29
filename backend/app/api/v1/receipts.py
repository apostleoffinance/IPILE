import hashlib
from datetime import UTC, datetime, time
from datetime import date as Date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.core.config import get_settings
from app.models.account import Account
from app.models.receipt import ReceiptDocument
from app.models.obligation import Obligation
from app.models.transaction import Transaction
from app.services.import_adapters import ImportRow
from app.services.imports import apply_import_rows
from app.services.receipt_ocr import extract_receipt
from app.services.obligations import generate_occurrences, obligation_category

router = APIRouter(prefix="/receipts", tags=["receipts"])
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}


class ReceiptCorrectionBody(BaseModel):
    document_reference: str | None = Field(default=None, max_length=120)
    due_date: Date | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=2)
    date: Date | None = None
    merchant: str | None = Field(default=None, max_length=200)
    currency: str | None = Field(default=None, min_length=3, max_length=3)


def _out(receipt: ReceiptDocument) -> dict:
    return {
        "id": str(receipt.id),
        "account_id": str(receipt.account_id),
        "document_type": receipt.document_type,
        "document_reference": receipt.document_reference,
        "due_date": receipt.due_date.isoformat() if receipt.due_date else None,
        "obligation_id": str(receipt.obligation_id) if receipt.obligation_id else None,
        "filename": receipt.filename,
        "media_type": receipt.media_type,
        "status": receipt.status,
        "merchant": receipt.merchant,
        "date": receipt.receipt_date.date().isoformat() if receipt.receipt_date else None,
        "amount": str(receipt.amount) if receipt.amount is not None else None,
        "currency": receipt.currency,
        "extracted": receipt.extracted,
        "transaction_id": str(receipt.transaction_id) if receipt.transaction_id else None,
        "created_at": receipt.created_at.isoformat() if receipt.created_at else None,
    }


@router.post("/preview", status_code=status.HTTP_201_CREATED)
async def preview_receipt(
    account_id: UUID = Form(...),
    file: UploadFile = File(...),
    document_type: str = Form(default="auto"),
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    if document_type not in {"auto", "receipt", "invoice"}:
        raise HTTPException(status_code=422, detail="Document type must be auto, receipt or invoice.")
    account = db.query(Account).filter(
        Account.id == account_id,
        Account.household_id == ctx.household.id,
        Account.deleted_at.is_(None),
        Account.access_scope == "shared",
    ).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Shared household account not found.")
    limit = get_settings().max_import_upload_bytes
    if limit < 1:
        raise HTTPException(status_code=503, detail="Receipt uploads are not configured.")
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(
            status_code=413,
            detail=f"Receipt exceeds the {limit}-byte upload limit.",
        )
    media_type = file.content_type or ""
    if media_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, WEBP image or PDF.")
    signatures = {
        "application/pdf": content.startswith(b"%PDF-"),
        "image/jpeg": content.startswith(b"\xff\xd8\xff"),
        "image/png": content.startswith(b"\x89PNG\r\n\x1a\n"),
    }
    if media_type in signatures and not signatures[media_type]:
        raise HTTPException(status_code=400, detail="File content does not match its media type.")
    digest = hashlib.sha256(content).hexdigest()
    existing = db.query(ReceiptDocument).filter(
        ReceiptDocument.household_id == ctx.household.id,
        ReceiptDocument.content_sha256 == digest,
    ).first()
    if existing:
        return _out(existing)
    try:
        extracted = extract_receipt(content, media_type)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    parsed_date = Date.fromisoformat(extracted["date"]) if extracted.get("date") else None
    amount = Decimal(extracted["amount"]) if extracted.get("amount") else None
    currency = extracted.get("currency") or account.currency or ctx.household.base_currency
    receipt = ReceiptDocument(
        household_id=ctx.household.id,
        account_id=account.id,
        filename=(file.filename or "receipt")[:200],
        media_type=media_type,
        content_sha256=digest,
        status="pending_review",
        extracted=extracted,
        document_type=(document_type if document_type != "auto" else extracted.get("document_type", "receipt")),
        document_reference=extracted.get("document_reference"),
        due_date=Date.fromisoformat(extracted["due_date"]) if extracted.get("due_date") else None,
        amount=amount,
        currency=currency,
        merchant=extracted.get("merchant"),
        receipt_date=(
            datetime.combine(parsed_date, time.min, tzinfo=UTC) if parsed_date else None
        ),
    )
    db.add(receipt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = db.query(ReceiptDocument).filter(
            ReceiptDocument.household_id == ctx.household.id,
            ReceiptDocument.content_sha256 == digest,
        ).first()
        if duplicate is None:
            raise
        return _out(duplicate)
    db.refresh(receipt)
    return _out(receipt)


@router.get("", response_model=list[dict])
def list_receipts(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ReceiptDocument)
        .filter(ReceiptDocument.household_id == ctx.household.id)
        .order_by(ReceiptDocument.created_at.desc())
        .limit(100)
        .all()
    )
    return [_out(row) for row in rows]


@router.patch("/{receipt_id}")
def correct_receipt(
    receipt_id: UUID,
    payload: ReceiptCorrectionBody,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    receipt = db.query(ReceiptDocument).filter(
        ReceiptDocument.id == receipt_id,
        ReceiptDocument.household_id == ctx.household.id,
    ).with_for_update().first()
    if receipt is None:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    if receipt.status != "pending_review":
        raise HTTPException(status_code=409, detail="Only pending receipts can be corrected.")
    changes = payload.model_dump(exclude_unset=True)
    if "document_reference" in changes:
        receipt.document_reference = changes["document_reference"]
    if "due_date" in changes:
        receipt.due_date = changes["due_date"]
    if "amount" in changes:
        receipt.amount = changes["amount"]
    if "date" in changes:
        value = changes["date"]
        receipt.receipt_date = (
            datetime.combine(value, time.min, tzinfo=UTC) if value else None
        )
    if "merchant" in changes:
        receipt.merchant = changes["merchant"]
    if "currency" in changes:
        receipt.currency = changes["currency"].upper() if changes["currency"] else None
    db.add(receipt)
    db.commit()
    db.refresh(receipt)
    return _out(receipt)


@router.post("/{receipt_id}/approve")
def approve_receipt(
    receipt_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    receipt = db.query(ReceiptDocument).filter(
        ReceiptDocument.id == receipt_id,
        ReceiptDocument.household_id == ctx.household.id,
    ).with_for_update().first()
    if receipt is None:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    if receipt.document_type != "receipt":
        raise HTTPException(status_code=409, detail="Invoices must be recorded as payables, not posted as paid expenses.")
    if receipt.status != "pending_review":
        raise HTTPException(status_code=409, detail="Receipt is no longer awaiting review.")
    if receipt.amount is None or receipt.receipt_date is None:
        raise HTTPException(
            status_code=422,
            detail="Receipt needs a manually confirmed amount and date.",
        )
    account = db.query(Account).filter(
        Account.id == receipt.account_id,
        Account.household_id == ctx.household.id,
        Account.deleted_at.is_(None),
        Account.access_scope == "shared",
    ).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Shared household account not found.")
    if receipt.currency != (account.currency or ctx.household.base_currency):
        raise HTTPException(
            status_code=422,
            detail="Receipt currency does not match the selected account.",
        )
    external_id = f"receipt:{receipt.content_sha256}"
    existing = db.query(Transaction).filter(
        Transaction.household_id == ctx.household.id,
        Transaction.external_id == external_id,
        Transaction.deleted_at.is_(None),
    ).first()
    if existing:
        receipt.status = "duplicate"
        receipt.transaction_id = existing.id
        db.add(receipt)
        db.commit()
        db.refresh(receipt)
        return _out(receipt)
    row = ImportRow(
        date=receipt.receipt_date.date(),
        amount=receipt.amount,
        type="expense",
        description=f"Receipt: {receipt.merchant or receipt.filename or 'Purchase'}",
        external_id=external_id,
        merchant=receipt.merchant,
    )
    applied = apply_import_rows(
        db, ctx.household, account, [row], source="receipt_ocr", filename=receipt.filename
    )
    if applied.created_count != 1 or applied.error_count:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Receipt transaction could not be posted safely.",
        )
    tx = db.query(Transaction).filter(
        Transaction.household_id == ctx.household.id,
        Transaction.external_id == external_id,
        Transaction.deleted_at.is_(None),
    ).first()
    receipt.status = "approved"
    receipt.transaction_id = tx.id if tx else None
    db.add(receipt)
    db.delete(applied)
    db.commit()
    db.refresh(receipt)
    return _out(receipt)


@router.post("/{receipt_id}/reject")
def reject_receipt(
    receipt_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    receipt = db.query(ReceiptDocument).filter(
        ReceiptDocument.id == receipt_id,
        ReceiptDocument.household_id == ctx.household.id,
    ).with_for_update().first()
    if receipt is None:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    if receipt.status != "pending_review":
        raise HTTPException(status_code=409, detail="Receipt is no longer awaiting review.")
    receipt.status = "rejected"
    db.add(receipt)
    db.commit()
    db.refresh(receipt)
    return _out(receipt)



@router.post("/{receipt_id}/record-payable")
def record_invoice_payable(
    receipt_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    receipt = db.query(ReceiptDocument).filter(
        ReceiptDocument.id == receipt_id,
        ReceiptDocument.household_id == ctx.household.id,
    ).with_for_update().first()
    if receipt is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if receipt.document_type != "invoice":
        raise HTTPException(status_code=409, detail="Only invoice documents can create a payable.")
    if receipt.obligation_id is not None:
        obligation = db.query(Obligation).filter(
            Obligation.id == receipt.obligation_id,
            Obligation.household_id == ctx.household.id,
        ).first()
        if obligation is not None:
            return {**_out(receipt), "obligation": {
                "id": str(obligation.id), "name": obligation.name,
                "amount": str(obligation.amount), "due_date": obligation.next_due_date.isoformat(),
            }}
    if receipt.status != "pending_review":
        raise HTTPException(status_code=409, detail="Invoice is no longer awaiting review.")
    if receipt.amount is None or receipt.due_date is None:
        raise HTTPException(
            status_code=422,
            detail="Confirm the invoice amount and due date before recording the payable.",
        )
    if (receipt.currency or "").upper() != ctx.household.base_currency.upper():
        raise HTTPException(
            status_code=422,
            detail="Invoice currency must match the household base currency before it can become a household payable.",
        )
    account = db.query(Account).filter(
        Account.id == receipt.account_id,
        Account.household_id == ctx.household.id,
        Account.access_scope == "shared",
        Account.deleted_at.is_(None),
    ).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Shared household account not found.")
    obligation = Obligation(
        household_id=ctx.household.id,
        name=(receipt.merchant or receipt.document_reference or receipt.filename or "Invoice payable")[:200],
        amount=receipt.amount,
        currency=ctx.household.base_currency,
        frequency="one_time",
        next_due_date=receipt.due_date,
        priority="medium",
        sinking_fund=False,
        auto_allocate=False,
        category_id=obligation_category(db, ctx.household.id).id,
        status="active",
    )
    db.add(obligation)
    db.flush()
    generate_occurrences(db, obligation)
    receipt.obligation_id = obligation.id
    receipt.status = "approved"
    db.add(receipt)
    db.commit()
    db.refresh(receipt)
    return {**_out(receipt), "obligation": {
        "id": str(obligation.id), "name": obligation.name,
        "amount": str(obligation.amount), "due_date": obligation.next_due_date.isoformat(),
    }}
