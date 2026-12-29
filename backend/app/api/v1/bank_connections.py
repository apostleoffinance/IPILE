import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.core.config import get_settings
from app.models.account import Account
from app.models.banking import BankConnection, BankSyncRun, BankWebhookEvent
from app.services.bank_security import (
    decrypt_provider_account_id,
    encrypt_provider_account_id,
    provider_account_hash,
)
from app.services.mono import MonoAPIError, MonoClient, MonoReauthRequired
from app.services.reconciliation import create_mono_session, minor_to_major

router = APIRouter(prefix="/bank-connections", tags=["bank-connectivity"])
webhook_router = APIRouter(prefix="/webhooks", tags=["bank-webhooks"])


def _client():
    settings = get_settings()
    if not settings.mono_connect_configured:
        raise HTTPException(status_code=503, detail="Bank connectivity is not configured.")
    return settings, MonoClient(settings.mono_secret_key)


def _out(row):
    return {"id": str(row.id), "account_id": str(row.account_id), "provider": row.provider,
        "institution_name": row.institution_name, "masked_account_number": row.masked_account_number,
        "currency": row.currency, "status": row.status, "data_status": row.data_status,
        "provider_balance": str(row.provider_balance) if row.provider_balance is not None else None,
        "provider_balance_as_of": row.provider_balance_as_of.isoformat() if row.provider_balance_as_of else None,
        "last_synced_at": row.last_synced_at.isoformat() if row.last_synced_at else None,
        "last_error": row.last_error, "created_at": row.created_at.isoformat() if row.created_at else None}


def _shared_account(db, household_id, account_id):
    account = db.query(Account).filter(Account.id == account_id, Account.household_id == household_id,
        Account.access_scope == "shared", Account.deleted_at.is_(None)).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Shared household account not found.")
    return account


@router.post("/initiate", status_code=201)
def initiate(account_id: UUID, ctx: HouseholdContext = Depends(require_roles("owner", "partner")), db: Session = Depends(get_db)):
    settings, client = _client()
    account = _shared_account(db, ctx.household.id, account_id)
    reference = secrets.token_urlsafe(32)
    row = BankConnection(household_id=ctx.household.id, account_id=account.id,
        created_by_member_id=ctx.member.id, provider="mono", link_reference=reference)
    db.add(row)
    db.flush()
    try:
        url = client.initiate_linking(customer_name=ctx.user.display_name, customer_email=ctx.user.email,
            reference=reference, redirect_url=settings.mono_redirect_url)
        db.commit()
        db.refresh(row)
    except MonoAPIError as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        client.close()
    return {"connection": _out(row), "mono_url": url}


@router.get("", response_model=list[dict])
def list_connections(ctx: HouseholdContext = Depends(require_roles("owner", "partner")), db: Session = Depends(get_db)):
    rows = db.query(BankConnection).filter(BankConnection.household_id == ctx.household.id).order_by(BankConnection.created_at.desc()).limit(100).all()
    return [_out(row) for row in rows]


@router.post("/{connection_id}/reauthorize")
def reauthorize(connection_id: UUID, ctx: HouseholdContext = Depends(require_roles("owner", "partner")), db: Session = Depends(get_db)):
    settings, client = _client()
    row = db.query(BankConnection).filter(BankConnection.id == connection_id,
        BankConnection.household_id == ctx.household.id, BankConnection.provider == "mono").with_for_update().first()
    if row is None:
        client.close()
        raise HTTPException(status_code=404, detail="Bank connection not found.")
    if row.status != "reauth_required" or not row.provider_account_id_encrypted:
        client.close()
        raise HTTPException(status_code=409, detail="This connection cannot be re-authorised.")
    reference = secrets.token_urlsafe(32)
    try:
        url = client.initiate_reauthorization(account_id=decrypt_provider_account_id(row.provider_account_id_encrypted),
            reference=reference, redirect_url=settings.mono_redirect_url)
        row.link_reference, row.status, row.data_status, row.last_error = reference, "reauthorizing", "PROCESSING", None
        db.add(row)
        db.commit()
        db.refresh(row)
    except (MonoAPIError, RuntimeError) as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    finally:
        client.close()
    return {"connection": _out(row), "mono_url": url}


def _sync_run_out(row: BankSyncRun) -> dict:
    return {
        "id": str(row.id),
        "connection_id": str(row.connection_id),
        "reconciliation_session_id": str(row.reconciliation_session_id) if row.reconciliation_session_id else None,
        "retry_of_id": str(row.retry_of_id) if row.retry_of_id else None,
        "trigger_type": row.trigger_type,
        "status": row.status,
        "attempt": row.attempt,
        "fetched_count": row.fetched_count,
        "staged_count": row.staged_count,
        "duplicate_count": row.duplicate_count,
        "rejected_count": row.rejected_count,
        "error_code": row.error_code,
        "error_message": row.error_message,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
    }


def _perform_sync(
    connection_id: UUID,
    ctx: HouseholdContext,
    db: Session,
    *,
    retry_of: BankSyncRun | None = None,
) -> dict:
    _settings, client = _client()
    connection = db.query(BankConnection).filter(
        BankConnection.id == connection_id,
        BankConnection.household_id == ctx.household.id,
        BankConnection.provider == "mono",
    ).with_for_update().first()
    if connection is None:
        client.close()
        raise HTTPException(status_code=404, detail="Bank connection not found.")
    if connection.status != "active" or connection.data_status not in {"AVAILABLE", "PARTIAL"}:
        client.close()
        raise HTTPException(status_code=409, detail="Bank transaction data is not available yet.")
    try:
        account = _shared_account(db, ctx.household.id, connection.account_id)
    except Exception:
        client.close()
        raise
    attempt = (retry_of.attempt + 1) if retry_of else 1
    if attempt > 3:
        client.close()
        raise HTTPException(status_code=409, detail="Maximum automatic retry attempts reached.")
    run = BankSyncRun(
        household_id=ctx.household.id,
        connection_id=connection.id,
        retry_of_id=retry_of.id if retry_of else None,
        trigger_type="retry" if retry_of else "manual",
        status="running",
        attempt=attempt,
    )
    try:
        db.add(run)
        db.commit()
        db.refresh(run)
    except Exception:
        db.rollback()
        client.close()
        raise
    try:
        session = create_mono_session(
            db, connection=connection, account=account, client=client
        )
        now = datetime.now(UTC)
        run.reconciliation_session_id = session.id
        run.fetched_count = session.total_rows + session.duplicate_rows + session.rejected_rows
        run.staged_count = session.total_rows
        run.duplicate_count = session.duplicate_rows
        run.rejected_count = session.rejected_rows
        run.status = "partial" if session.rejected_rows else "succeeded"
        run.error_code = "partial_provider_data" if session.rejected_rows else None
        run.error_message = (
            "Some provider rows were skipped because required transaction fields were missing or invalid."
            if session.rejected_rows else None
        )
        run.completed_at = now
        connection.last_synced_at = now
        connection.last_error = run.error_message
        db.add_all([run, connection])
        db.commit()
        db.refresh(run)
        return {
            "session_id": str(session.id),
            "total_rows": session.total_rows,
            "duplicate_rows": session.duplicate_rows,
            "matched_count": session.matched_count,
            "suggested_count": session.suggested_count,
            "unmatched_count": session.unmatched_count,
            "conflict_count": session.conflict_count,
            "sync_run": _sync_run_out(run),
        }
    except MonoReauthRequired as exc:
        db.rollback()
        run = db.query(BankSyncRun).filter(BankSyncRun.id == run.id).first()
        connection = db.query(BankConnection).filter(
            BankConnection.id == connection_id,
            BankConnection.household_id == ctx.household.id,
        ).first()
        if run:
            run.status = "reauth_required"
            run.error_code = "reauth_required"
            run.error_message = "The bank requires renewed customer authorisation."
            run.completed_at = datetime.now(UTC)
            db.add(run)
        if connection:
            connection.status = "reauth_required"
            connection.last_error = "The bank requires renewed customer authorisation."
            db.add(connection)
        db.commit()
        raise HTTPException(status_code=409, detail="Bank authorisation must be renewed.") from exc
    except (MonoAPIError, RuntimeError, ValueError) as exc:
        db.rollback()
        run = db.query(BankSyncRun).filter(BankSyncRun.id == run.id).first()
        connection = db.query(BankConnection).filter(
            BankConnection.id == connection_id,
            BankConnection.household_id == ctx.household.id,
        ).first()
        safe_message = (
            "The bank provider request failed."
            if isinstance(exc, MonoAPIError)
            else "The provider returned transaction data that could not be processed safely."
        )
        if run:
            run.status = "failed"
            run.error_code = "provider_error" if isinstance(exc, MonoAPIError) else "invalid_provider_data"
            run.error_message = safe_message
            run.completed_at = datetime.now(UTC)
            db.add(run)
        if connection:
            connection.last_error = safe_message
            db.add(connection)
        db.commit()
        raise HTTPException(status_code=502, detail=safe_message) from exc
    except Exception as exc:
        db.rollback()
        run = db.query(BankSyncRun).filter(BankSyncRun.id == run.id).first()
        connection = db.query(BankConnection).filter(
            BankConnection.id == connection_id,
            BankConnection.household_id == ctx.household.id,
        ).first()
        if run:
            run.status = "failed"
            run.error_code = "internal_sync_error"
            run.error_message = "The synchronization could not be completed. You can retry safely."
            run.completed_at = datetime.now(UTC)
            db.add(run)
        if connection:
            connection.last_error = "The synchronization could not be completed."
            db.add(connection)
        db.commit()
        raise HTTPException(status_code=502, detail="The synchronization could not be completed. You can retry safely.") from exc
    finally:
        client.close()


@router.get("/{connection_id}/sync-runs", response_model=list[dict])
def list_sync_runs(
    connection_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    connection = db.query(BankConnection.id).filter(
        BankConnection.id == connection_id,
        BankConnection.household_id == ctx.household.id,
    ).first()
    if connection is None:
        raise HTTPException(status_code=404, detail="Bank connection not found.")
    rows = (
        db.query(BankSyncRun)
        .filter(
            BankSyncRun.connection_id == connection_id,
            BankSyncRun.household_id == ctx.household.id,
        )
        .order_by(BankSyncRun.started_at.desc())
        .limit(50)
        .all()
    )
    return [_sync_run_out(row) for row in rows]


@router.post("/{connection_id}/sync")
def sync(
    connection_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    return _perform_sync(connection_id, ctx, db)


@router.post("/{connection_id}/sync-runs/{run_id}/retry")
def retry_sync(
    connection_id: UUID,
    run_id: UUID,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    previous = db.query(BankSyncRun).filter(
        BankSyncRun.id == run_id,
        BankSyncRun.connection_id == connection_id,
        BankSyncRun.household_id == ctx.household.id,
    ).first()
    if previous is None:
        raise HTTPException(status_code=404, detail="Synchronization run not found.")
    if previous.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed synchronization runs can be retried.")
    if previous.attempt >= 3:
        raise HTTPException(status_code=409, detail="Maximum retry attempts reached.")
    return _perform_sync(connection_id, ctx, db, retry_of=previous)


@router.post("/{connection_id}/disconnect")
def disconnect(connection_id: UUID, ctx: HouseholdContext = Depends(require_roles("owner", "partner")), db: Session = Depends(get_db)):
    _settings, client = _client()
    row = db.query(BankConnection).filter(BankConnection.id == connection_id,
        BankConnection.household_id == ctx.household.id, BankConnection.provider == "mono").with_for_update().first()
    if row is None:
        client.close()
        raise HTTPException(status_code=404, detail="Bank connection not found.")
    if row.status != "unlinked":
        if not row.provider_account_id_encrypted:
            client.close()
            raise HTTPException(status_code=409, detail="No active provider account to disconnect.")
        try:
            client.unlink_account(decrypt_provider_account_id(row.provider_account_id_encrypted))
        except (MonoAPIError, RuntimeError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        finally:
            client.close()
        row.status, row.data_status = "unlinked", "UNAVAILABLE"
        row.provider_account_id_encrypted = row.provider_account_id_hash = None
        row.provider_balance = row.provider_balance_as_of = None
        row.revoked_at = datetime.now(UTC)
        db.add(row)
        db.commit()
        db.refresh(row)
    else:
        client.close()
    return _out(row)


@webhook_router.post("/mono")
async def mono_webhook(request: Request, mono_webhook_secret: str | None = Header(default=None, alias="mono-webhook-secret"), db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.mono_webhook_secret:
        raise HTTPException(status_code=503, detail="Mono webhooks are not configured.")
    if not mono_webhook_secret or not hmac.compare_digest(mono_webhook_secret, settings.mono_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook credentials.")
    raw = await request.body()
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook payload.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise HTTPException(status_code=400, detail="Invalid webhook payload.")
    event_type = str(payload.get("event") or "")
    if not event_type.startswith("mono.events."):
        raise HTTPException(status_code=400, detail="Unsupported webhook event.")
    event_id = str(payload.get("event_id") or hashlib.sha256(raw).hexdigest())
    digest = hashlib.sha256(raw).hexdigest()
    if db.query(BankWebhookEvent.id).filter(BankWebhookEvent.provider == "mono", BankWebhookEvent.event_id == event_id).first():
        return {"received": True, "duplicate": True}
    db.add(BankWebhookEvent(provider="mono", event_id=event_id[:160], event_type=event_type[:120], payload_sha256=digest))
    data = payload["data"]
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    reference = str(meta.get("ref") or "")
    now = datetime.now(UTC)

    if event_type == "mono.events.account_connected":
        provider_id = str(data.get("id") or "")
        row = db.query(BankConnection).filter(BankConnection.provider == "mono",
            BankConnection.link_reference == reference, BankConnection.status == "pending").with_for_update().first()
        if row and provider_id:
            account_hash = provider_account_hash(provider_id)
            already = db.query(BankConnection.id).filter(BankConnection.household_id == row.household_id,
                BankConnection.provider == "mono", BankConnection.provider_account_id_hash == account_hash,
                BankConnection.id != row.id, BankConnection.status != "unlinked").first()
            if already:
                row.status, row.last_error = "error", "This bank account is already connected to this household."
            else:
                row.provider_account_id_encrypted = encrypt_provider_account_id(provider_id)
                row.provider_account_id_hash = account_hash
                row.data_status, row.status = str(meta.get("data_status") or "PROCESSING").upper(), "pending_data"
            db.add(row)

    elif event_type == "mono.events.account_updated":
        bank = data.get("account") if isinstance(data.get("account"), dict) else {}
        provider_id = str(bank.get("_id") or bank.get("id") or "")
        row = db.query(BankConnection).filter(BankConnection.provider == "mono", BankConnection.link_reference == reference).with_for_update().first() if reference else None
        if row is None and provider_id:
            row = db.query(BankConnection).filter(BankConnection.provider == "mono", BankConnection.provider_account_id_hash == provider_account_hash(provider_id)).with_for_update().first()
        if row and row.status not in {"unlinked", "error"}:
            currency = str(bank.get("currency") or row.currency or "").upper()
            account = db.query(Account).filter(Account.id == row.account_id, Account.household_id == row.household_id, Account.access_scope == "shared").first()
            institution = bank.get("institution") if isinstance(bank.get("institution"), dict) else {}
            row.institution_name = str(institution.get("name") or "")[:200] or None
            digits = "".join(c for c in str(bank.get("accountNumber") or bank.get("account_number") or "") if c.isdigit())
            row.masked_account_number = digits[-4:] if digits else None
            row.currency = currency or row.currency
            row.data_status = str(meta.get("data_status") or "PROCESSING").upper()
            if account is None or (currency and currency != account.currency.upper()):
                row.status, row.last_error = "error", "Connected bank currency does not match the selected household account."
            else:
                if bank.get("balance") is not None and currency:
                    try:
                        row.provider_balance = minor_to_major(bank["balance"], currency, allow_nonpositive=True)
                        row.provider_balance_as_of = now
                    except ValueError:
                        row.provider_balance = None
                retrieved = {str(x).lower() for x in (meta.get("retrieved_data") or [])}
                if row.data_status == "AVAILABLE" or (row.data_status == "PARTIAL" and "transactions" in retrieved):
                    row.status, row.last_error = "active", None
                elif row.data_status in {"FAILED", "UNAVAILABLE"}:
                    row.status, row.last_error = "error", "Mono could not retrieve usable bank data."
                else:
                    row.status = "pending_data"
            db.add(row)

    elif event_type == "mono.events.account_unlinked":
        bank = data.get("account") if isinstance(data.get("account"), dict) else {}
        provider_id = str(bank.get("_id") or bank.get("id") or data.get("id") or "")
        row = db.query(BankConnection).filter(BankConnection.provider == "mono",
            BankConnection.provider_account_id_hash == provider_account_hash(provider_id)).with_for_update().first() if provider_id else None
        if row:
            row.status, row.data_status = "unlinked", "UNAVAILABLE"
            row.provider_account_id_encrypted = row.provider_account_id_hash = None
            row.provider_balance = row.provider_balance_as_of = None
            row.revoked_at = now
            db.add(row)

    elif event_type == "mono.events.account_reauthorized":
        bank = data.get("account") if isinstance(data.get("account"), dict) else {}
        provider_id = str(bank.get("_id") or bank.get("id") or "")
        row = db.query(BankConnection).filter(
            BankConnection.provider == "mono",
            BankConnection.provider_account_id_hash == provider_account_hash(provider_id),
        ).with_for_update().first() if provider_id else None
        if row and row.status != "unlinked":
            row.status = "pending_data"
            row.data_status = "PROCESSING"
            row.last_error = None
            db.add(row)

    elif event_type == "mono.events.account_connected.failed":
        row = db.query(BankConnection).filter(BankConnection.provider == "mono",
            BankConnection.link_reference == reference, BankConnection.status == "pending").with_for_update().first()
        if row:
            row.status, row.last_error = "error", "Bank account authorisation was not completed."
            db.add(row)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(BankWebhookEvent.id).filter(BankWebhookEvent.provider == "mono", BankWebhookEvent.event_id == event_id).first():
            return {"received": True, "duplicate": True}
        raise
    return {"received": True, "duplicate": False}
