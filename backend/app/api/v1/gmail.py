from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from email.utils import parseaddr, parsedate_to_datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.core.config import get_settings
from app.models.gmail import GmailConnection
from app.models.household import Household
from app.models.imports import ImportJob
from app.models.transaction import Transaction
from app.services.email_imports import (
    apply_alert_automation,
    classify_bank_alert_intent,
    classify_bank_alert_rejection,
    extract_transaction_reference,
    identify_email_provider,
    parse_bank_alert,
    safe_sender_label,
)
from app.services.gmail import (
    authorization_url,
    decrypt_refresh_token,
    encrypt_refresh_token,
    exchange_code,
    extract_message,
    fetch_message,
    gmail_get,
    list_recent_messages,
    refresh_access_token,
    revoke_refresh_token,
)
from app.services.transaction_intelligence import enrich_bank_alert

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/imports", tags=["imports"])


class PreferencesBody(BaseModel):
    automation_mode: str = Field(
        pattern="^(review_everything|auto_trusted|full_automation)$"
    )


def _frontend_redirect(result: str) -> RedirectResponse:
    origins = get_settings().cors_origin_list
    origin = origins[0] if origins else "https://ipile.app"
    return RedirectResponse(f"{origin.rstrip('/')}/money/import?gmail={result}", status_code=303)


def _sender_allowed(sender: str) -> bool:
    # Parse the mailbox rather than splitting the raw display-name header.
    # This keeps the allowlist decision tied to the actual From address.
    address = parseaddr(sender)[1].strip().lower()
    if address.count("@") != 1:
        return False
    domain = address.rsplit("@", 1)[-1]
    return bool(domain and any(
        domain == allowed or domain.endswith("." + allowed)
        for allowed in get_settings().gmail_sender_domain_list
    ))


def _gmail_dmarc_passes_for_sender(sender: str, authentication_results: str) -> bool:
    sender_address = parseaddr(sender)[1].lower()
    sender_domain = sender_address.rsplit("@", 1)[-1]
    match = re.search(
        r"\bdmarc=pass\b.*?\bheader\.from=([a-z0-9.-]+)",
        authentication_results,
        re.IGNORECASE,
    )
    return bool(match and sender_domain and match.group(1).lower() == sender_domain)


def _message_diagnostic_timestamps(message: dict[str, str]) -> dict[str, str | None]:
    """Return safe message receipt and processing timestamps; never include body content."""
    received_at = None
    internal_date = message.get("internal_date")
    if internal_date:
        try:
            internal_ms = int(internal_date)
            if internal_ms > 0:
                received_at = datetime.fromtimestamp(internal_ms / 1000, tz=UTC)
        except (TypeError, ValueError, OverflowError, OSError):
            received_at = None
    if received_at is None and message.get("date"):
        try:
            received_at = parsedate_to_datetime(message["date"])
            if received_at.tzinfo is None:
                received_at = received_at.replace(tzinfo=UTC)
            else:
                received_at = received_at.astimezone(UTC)
        except (TypeError, ValueError, OverflowError):
            received_at = None
    return {
        "received_at": received_at.isoformat() if received_at else None,
        "processed_at": datetime.now(UTC).isoformat(),
    }


def _save_alert(db: Session, connection: GmailConnection, message: dict[str, str]) -> str:
    # Check delivery identity before any rejection path so overlapping sync
    # windows do not create duplicate rejected jobs.
    message_id = message.get("message_id", "")
    if message_id:
        duplicate = db.query(ImportJob).filter(
            ImportJob.household_id == connection.household_id,
            ImportJob.source == "email",
            ImportJob.result["message_id"].as_string() == message_id,
        ).first()
        if duplicate:
            return "duplicate"
    if not _sender_allowed(message["from"]):
        return "ignored"
    if not _gmail_dmarc_passes_for_sender(
        message["from"], message.get("authentication_results", "")
    ):
        reason = "Sender authentication did not pass aligned DMARC verification."
        db.add(ImportJob(
            household_id=connection.household_id, source="email",
            filename=message["subject"][:200], status="rejected", error_count=1,
            result={
                "sender": safe_sender_label(message["from"]), "subject": message["subject"][:200],
                "message_id": message["message_id"], "provider": "gmail",
                "institution": identify_email_provider(message["from"]),
                **_message_diagnostic_timestamps(message),
                "rejection": {"category": "sender_authentication", "reason": reason},
                "errors": [reason],
            },
        ))
        db.flush()
        return "rejected"
    intent = classify_bank_alert_intent(message["subject"], message["body"])
    if intent != "transaction_alert":
        # Preserve a lightweight diagnostic record without creating a rejected
        # transaction import or exposing/storing the email body.
        db.add(ImportJob(
            household_id=connection.household_id,
            source="email",
            filename=message["subject"][:200],
            status="ignored",
            error_count=0,
            result={
                "sender": safe_sender_label(message["from"]),
                "message_id": message["message_id"],
                "provider": "gmail",
                "institution": identify_email_provider(message["from"]),
                "subject": message["subject"][:200],
                "intent": intent,
                **_message_diagnostic_timestamps(message),
                "rejection": {
                    "category": "non_transaction",
                    "reason": "Email was not classified as a transaction alert.",
                },
            },
        ))
        db.flush()
        return "ignored"
    if not message["body"]:
        reason = (
            "Email has no readable text body; this format is not supported "
            "by the email parser."
        )
        db.add(ImportJob(
            household_id=connection.household_id, source="email",
            filename=message["subject"][:200], status="rejected", error_count=1,
            result={
                "sender": safe_sender_label(message["from"]), "subject": message["subject"][:200],
                "message_id": message["message_id"], "provider": "gmail",
                "institution": identify_email_provider(message["from"]),
                **_message_diagnostic_timestamps(message),
                "rejection": {"category": "unsupported_format", "reason": reason},
                "errors": [reason],
            },
        ))
        db.flush()
        return "rejected"
    try:
        row = parse_bank_alert(
            sender=message["from"],
            subject=message["subject"],
            body=message["body"],
            email_date=message["date"],
            message_id=message["message_id"],
        )
    except ValueError as exc:
        db.add(ImportJob(
            household_id=connection.household_id,
            source="email",
            filename=message["subject"][:200],
            status="rejected",
            error_count=1,
            result={
                "sender": safe_sender_label(message["from"]),
                "message_id": message["message_id"],
                "provider": "gmail",
                "institution": identify_email_provider(message["from"]),
                "subject": message["subject"][:200],
                **_message_diagnostic_timestamps(message),
                "rejection": {
                    "category": classify_bank_alert_rejection(str(exc)),
                    "reason": str(exc),
                },
                "errors": [str(exc)],
            },
        ))
        db.flush()
        return "rejected"
    if db.query(Transaction.id).filter(
        Transaction.household_id == connection.household_id,
        Transaction.external_id == row.external_id,
        Transaction.deleted_at.is_(None),
    ).first():
        return "duplicate"
    pending = db.query(ImportJob).filter(
        ImportJob.household_id == connection.household_id,
        ImportJob.source == "email",
        ImportJob.status == "pending_review",
    ).all()
    if any(
        item.get("external_id") == row.external_id
        for job in pending
        for item in job.result.get("rows", [])
    ):
        return "duplicate"

    row, suggested, intelligence = enrich_bank_alert(
        db,
        connection.household_id,
        row,
        sender=message["from"],
        provider="gmail",
        provider_event_id=message["message_id"],
        sender_verified=True,
        classification_context=message["body"],
    )
    job = ImportJob(
        household_id=connection.household_id,
        source="email",
        filename=message["subject"][:200],
        status="pending_review",
        result={
            "sender": safe_sender_label(message["from"]),
            "message_id": message["message_id"],
            "provider": "gmail",
                "institution": identify_email_provider(message["from"]),
            **_message_diagnostic_timestamps(message),
            "suggested_account_id": str(suggested.id) if suggested else None,
            "account_match": intelligence["account_match"],
            "intelligence": intelligence,
            "rows": [{
                "date": row.date.isoformat(),
                "amount": str(row.amount),
                "currency": row.currency,
                "type": row.type,
                "description": row.description,
                "external_id": row.external_id,
                "reference": extract_transaction_reference(
                    " ".join((message["subject"], message["body"])), message["from"]
                ),
                "merchant": row.merchant,
                "category_name": row.category_name,
            }],
        },
    )
    household = db.query(Household).filter(Household.id == connection.household_id).first()
    auto_posted = False
    if household is not None:
        auto_posted = apply_alert_automation(db, household, job, row, suggested)
    db.add(job)
    db.flush()
    return "auto_posted" if auto_posted else "queued"


def _sync_connection(db: Session, row: GmailConnection) -> dict[str, int]:
    if not row.enabled or not row.refresh_token_encrypted:
        return {
            "scanned": 0, "queued": 0, "auto_posted": 0,
            "rejected": 0, "ignored": 0, "duplicate": 0,
            "pending_review_total": 0, "rejected_total": 0,
        }
    token = refresh_access_token(decrypt_refresh_token(row.refresh_token_encrypted))
    counts = {
        "scanned": 0, "queued": 0, "auto_posted": 0,
        "rejected": 0, "ignored": 0, "duplicate": 0,
    }
    provider_outcomes: dict[str, dict[str, int]] = {}
    rejection_categories: dict[str, int] = {}
    latest = row.last_message_internal_date or int(datetime.now(UTC).timestamp() * 1000)
    sender_domains = get_settings().gmail_sender_domain_list
    for item in list_recent_messages(token, row.last_message_internal_date, sender_domains):
        message = extract_message(fetch_message(token, str(item["id"])))
        counts["scanned"] += 1
        latest = max(latest, int(message.get("internal_date") or 0))
        result = _save_alert(db, row, message)
        if result in counts:
            counts[result] += 1
        provider = identify_email_provider(message.get("from", ""))
        provider_outcomes.setdefault(provider, {})
        provider_outcomes[provider][result] = provider_outcomes[provider].get(result, 0) + 1
        if result == "rejected":
            rejected_job = db.query(ImportJob).filter(
                ImportJob.household_id == row.household_id,
                ImportJob.source == "email",
                ImportJob.result["message_id"].as_string() == message.get("message_id", ""),
            ).order_by(ImportJob.created_at.desc()).first()
            rejection = (rejected_job.result or {}).get("rejection", {}) if rejected_job else {}
            category = str(rejection.get("category") or "unclassified")
            rejection_categories[category] = rejection_categories.get(category, 0) + 1
    row.last_message_internal_date = latest or None
    row.last_sync_at = datetime.now(UTC)
    row.last_error = None
    db.flush()
    counts["pending_review_total"] = db.query(ImportJob).filter(
        ImportJob.household_id == row.household_id,
        ImportJob.source == "email",
        ImportJob.status == "pending_review",
    ).count()
    counts["rejected_total"] = db.query(ImportJob).filter(
        ImportJob.household_id == row.household_id,
        ImportJob.source == "email",
        ImportJob.status == "rejected",
    ).count()
    row.last_sync_summary = {
        **counts,
        "provider_outcomes": provider_outcomes,
        "rejection_categories": rejection_categories,
        "last_checked_at": row.last_sync_at.isoformat(),
    }
    db.add(row)
    db.commit()
    return {**counts, "pending_review_total": counts["pending_review_total"],
            "rejected_total": counts["rejected_total"]}


@router.get("/gmail/connection")
def gmail_status(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    row = db.query(GmailConnection).filter(
        GmailConnection.household_id == ctx.household.id
    ).first()
    review_queue = {"pending_review": 0, "rejected": 0}
    if row and row.enabled:
        review_queue["pending_review"] = db.query(ImportJob).filter(
            ImportJob.household_id == ctx.household.id,
            ImportJob.source == "email",
            ImportJob.status == "pending_review",
        ).count()
        review_queue["rejected"] = db.query(ImportJob).filter(
            ImportJob.household_id == ctx.household.id,
            ImportJob.source == "email",
            ImportJob.status == "rejected",
        ).count()
    return {
        "connected": bool(row and row.enabled),
        "email_address": row.email_address if row and row.enabled else None,
        "last_sync_at": row.last_sync_at if row and row.enabled else None,
        "last_error": row.last_error if row and row.enabled else None,
        "last_sync_summary": row.last_sync_summary if row and row.enabled else None,
        "review_queue": review_queue,
    }


@router.post("/gmail/connect")
def gmail_connect(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.gmail_connect_configured:
        raise HTTPException(status_code=503, detail="Gmail connection is not configured yet.")
    state = secrets.token_urlsafe(32)
    row = db.query(GmailConnection).filter(
        GmailConnection.household_id == ctx.household.id
    ).first()
    if row is None:
        row = GmailConnection(household_id=ctx.household.id)
    row.state_hash = hashlib.sha256(state.encode()).hexdigest()
    row.state_expires_at = datetime.now(UTC) + timedelta(minutes=10)
    db.add(row)
    db.commit()
    return {"authorization_url": authorization_url(state)}


@router.get("/gmail/callback")
def gmail_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    if error or not code or not state:
        return _frontend_redirect("error")
    digest = hashlib.sha256(state.encode()).hexdigest()
    row = (
        db.query(GmailConnection)
        .filter(GmailConnection.state_hash == digest)
        .with_for_update()
        .first()
    )
    if row is None or row.state_expires_at is None:
        return _frontend_redirect("expired")
    expiry = row.state_expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=UTC)
    if expiry < datetime.now(UTC):
        row.state_hash = None
        row.state_expires_at = None
        db.add(row)
        db.commit()
        return _frontend_redirect("expired")
    stage = "token_exchange"
    try:
        token_data = exchange_code(code)
        refresh = token_data.get("refresh_token")
        if not refresh and row.refresh_token_encrypted:
            stage = "refresh_token_decryption"
            refresh = decrypt_refresh_token(row.refresh_token_encrypted)
        if not refresh:
            logger.warning("Gmail OAuth callback requires reauthorization: refresh token missing")
            return _frontend_redirect("reauthorize")
        stage = "gmail_profile_fetch"
        profile = gmail_get(str(token_data["access_token"]), "profile")
        stage = "refresh_token_encryption"
        encrypted_refresh = encrypt_refresh_token(str(refresh))
        row.email_address = str(profile.get("emailAddress") or "")[:320]
        row.google_subject = row.email_address
        row.refresh_token_encrypted = encrypted_refresh
        row.enabled = True
        row.revoked_at = None
        row.state_hash = None
        row.state_expires_at = None
        row.last_error = None
        db.add(row)
        stage = "database_commit"
        db.commit()
    except Exception as exc:
        db.rollback()
        # Deliberately log only the operation and exception class. HTTP/client
        # exception messages and tracebacks may contain request or response data.
        logger.error(
            "Gmail OAuth callback failed stage=%s exception_type=%s",
            stage,
            type(exc).__name__,
        )
        return _frontend_redirect("error")
    return _frontend_redirect("connected")


@router.post("/gmail/disconnect")
def gmail_disconnect(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    row = db.query(GmailConnection).filter(
        GmailConnection.household_id == ctx.household.id
    ).first()
    if row:
        if row.refresh_token_encrypted:
            try:
                revoke_refresh_token(decrypt_refresh_token(row.refresh_token_encrypted))
            except Exception:
                # Local disconnect must still immediately stop all future reads.
                pass
        row.enabled = False
        row.refresh_token_encrypted = None
        row.state_hash = None
        row.state_expires_at = None
        row.revoked_at = datetime.now(UTC)
        row.last_error = None
        db.add(row)
        db.commit()
    return {"connected": False}


@router.post("/gmail/sync")
def gmail_sync_now(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    row = db.query(GmailConnection).filter(
        GmailConnection.household_id == ctx.household.id,
        GmailConnection.enabled.is_(True),
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No Gmail account is connected.")
    try:
        return _sync_connection(db, row)
    except Exception as exc:
        row.last_error = "Gmail sync failed. Reconnect your inbox if the problem continues."
        db.add(row)
        db.commit()
        raise HTTPException(status_code=502, detail=row.last_error) from exc


@router.post("/gmail/sync/cron")
def gmail_sync_cron(
    x_gmail_sync_secret: str | None = Header(default=None, alias="X-Gmail-Sync-Secret"),
    db: Session = Depends(get_db),
):
    secret = get_settings().gmail_sync_secret
    if (
        not secret
        or not x_gmail_sync_secret
        or not hmac.compare_digest(secret, x_gmail_sync_secret)
    ):
        raise HTTPException(status_code=401, detail="Invalid Gmail sync credentials.")
    rows = db.query(GmailConnection).filter(GmailConnection.enabled.is_(True)).all()
    total = {
        "connections": len(rows),
        "scanned": 0,
        "queued": 0,
        "auto_posted": 0,
        "rejected": 0,
        "ignored": 0,
        "duplicate": 0,
        "pending_review_total": 0,
        "rejected_total": 0,
        "failed": 0,
    }
    for row in rows:
        try:
            result = _sync_connection(db, row)
            for key in (
                "scanned", "queued", "auto_posted", "rejected", "ignored", "duplicate",
                "pending_review_total", "rejected_total",
            ):
                total[key] += result[key]
        except Exception:
            db.rollback()
            row.last_error = "Gmail sync failed. Reconnect your inbox if the problem continues."
            db.add(row)
            db.commit()
            total["failed"] += 1
    return total


@router.get("/preferences")
def import_preferences(ctx: HouseholdContext = Depends(require_roles("owner", "partner"))):
    settings = ctx.household.settings or {}
    return {"automation_mode": settings.get("bank_alert_automation_mode", "review_everything")}


@router.put("/preferences")
def update_import_preferences(
    payload: PreferencesBody,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    settings = dict(ctx.household.settings or {})
    settings["bank_alert_automation_mode"] = payload.automation_mode
    ctx.household.settings = settings
    db.add(ctx.household)
    db.commit()
    return {"automation_mode": payload.automation_mode}
