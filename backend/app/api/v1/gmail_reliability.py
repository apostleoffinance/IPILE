"""Safe recovery and operational diagnostics for Gmail bank-alert imports.

Rejected messages are re-fetched from Gmail on demand. Message bodies are never
persisted; successful recovery always lands in manual review, never the ledger.
"""
from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from email.utils import parseaddr
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import HouseholdContext, get_db, require_roles
from app.core.config import get_settings
from app.models.gmail import GmailConnection
from app.models.imports import ImportJob
from app.models.transaction import Transaction
from app.services.email_imports import (
    classify_bank_alert_intent,
    classify_bank_alert_rejection,
    extract_transaction_reference,
    identify_email_provider,
    parse_bank_alert,
    safe_sender_label,
)
from app.services.gmail import (
    decrypt_refresh_token,
    extract_message,
    fetch_message,
    refresh_access_token,
)
from app.services.transaction_intelligence import enrich_bank_alert

router = APIRouter(prefix="/imports/gmail", tags=["imports"])


class ReprocessBody(BaseModel):
    limit: int = Field(default=50, ge=1, le=100)
    received_from: date | None = None
    received_to: date | None = None
    confirm: bool = False


def _connection(db: Session, household_id: UUID) -> GmailConnection:
    row = db.query(GmailConnection).filter(
        GmailConnection.household_id == household_id,
        GmailConnection.enabled.is_(True),
    ).first()
    if row is None or not row.refresh_token_encrypted:
        raise HTTPException(
            status_code=409,
            detail="Connect Gmail before retrying rejected alerts.",
        )
    return row


def _rejected_jobs(db: Session, household_id: UUID, payload: ReprocessBody) -> list[ImportJob]:
    query = db.query(ImportJob).filter(
        ImportJob.household_id == household_id,
        ImportJob.source == "email",
        ImportJob.status == "rejected",
        ImportJob.result["provider"].as_string() == "gmail",
        ImportJob.result["message_id"].as_string().is_not(None),
    )
    received_at = ImportJob.result["received_at"].as_string()
    if payload.received_from:
        start = datetime.combine(
            payload.received_from, datetime.min.time(), tzinfo=UTC
        )
        query = query.filter(
            (received_at >= start.isoformat())
            | (
                received_at.is_(None)
                & (ImportJob.created_at >= start)
            )
        )
    if payload.received_to:
        end = datetime.combine(
            payload.received_to + timedelta(days=1),
            datetime.min.time(),
            tzinfo=UTC,
        )
        query = query.filter(
            (received_at < end.isoformat())
            | (
                received_at.is_(None)
                & (ImportJob.created_at < end)
            )
        )
    return query.order_by(ImportJob.created_at.asc()).limit(payload.limit).all()


def _fetch_candidates(db: Session, household_id: UUID, payload: ReprocessBody):
    connection = _connection(db, household_id)
    token = refresh_access_token(decrypt_refresh_token(connection.refresh_token_encrypted))
    jobs = _rejected_jobs(db, household_id, payload)
    candidates = []
    for job in jobs:
        message_id = str((job.result or {}).get("message_id") or "")
        try:
            message = extract_message(fetch_message(token, message_id))
            sender = parseaddr(message.get("from", ""))[1].lower()
            domain = sender.rsplit("@", 1)[-1] if "@" in sender else ""
            allowed = domain in get_settings().gmail_sender_domain_list or any(
                domain.endswith("." + item) for item in get_settings().gmail_sender_domain_list
            )
            auth = message.get("authentication_results", "")
            import re
            match = re.search(r"\bdmarc=pass\b.*?\bheader\.from=([a-z0-9.-]+)", auth, re.I)
            authenticated = bool(match and match.group(1).lower() == domain)
            if not allowed:
                candidates.append((
                    job, message, None, "sender_not_allowlisted",
                    "Sender domain is not allowlisted.",
                ))
                continue
            if not authenticated:
                candidates.append((
                    job, message, None, "sender_authentication",
                    "Aligned DMARC verification did not pass.",
                ))
                continue
            intent = classify_bank_alert_intent(message.get("subject", ""), message.get("body", ""))
            if intent != "transaction_alert":
                candidates.append((
                    job, message, None, "non_transaction",
                    "Email is not a transaction alert.",
                ))
                continue
            row = parse_bank_alert(
                sender=message["from"], subject=message["subject"], body=message["body"],
                email_date=message["date"], message_id=message_id,
            )
            candidates.append((job, message, row, None, None))
        except ValueError as exc:
            candidates.append((job, None, None, classify_bank_alert_rejection(str(exc)), str(exc)))
        except Exception:
            # Do not expose Gmail API errors or message contents in diagnostics.
            candidates.append((
                job, None, None, "gmail_fetch_error",
                "Message could not be fetched from Gmail.",
            ))
    return candidates


def _is_duplicate(
    db: Session, household_id: UUID, external_id: str, current_job: ImportJob
) -> bool:
    existing = db.query(Transaction.id).filter(
        Transaction.household_id == household_id,
        Transaction.external_id == external_id,
        Transaction.deleted_at.is_(None),
    ).first()
    if existing:
        return True
    for job in db.query(ImportJob).filter(
        ImportJob.household_id == household_id,
        ImportJob.source == "email",
        ImportJob.status == "pending_review",
        ImportJob.id != current_job.id,
    ).all():
        if any(
            item.get("external_id") == external_id
            for item in (job.result or {}).get("rows", [])
        ):
            return True
    return False


def _provider_performance(jobs: list[ImportJob]) -> dict[str, dict[str, int | float]]:
    """Aggregate extraction success/failure counts by trusted provider."""
    totals: dict[str, Counter] = {}
    for job in jobs:
        result = job.result or {}
        provider = str(
            result.get("institution")
            or identify_email_provider(str(result.get("sender") or ""))
        )
        counts = totals.setdefault(provider, Counter())
        if job.status in {"pending_review", "approved"}:
            counts["successful"] += 1
        elif job.status == "rejected":
            counts["failed"] += 1
        elif job.status == "ignored":
            counts["ignored"] += 1
    output = {}
    for provider, counts in sorted(totals.items()):
        attempted = counts["successful"] + counts["failed"]
        output[provider] = {
            "successful": counts["successful"], "failed": counts["failed"],
            "ignored": counts["ignored"], "attempted": attempted,
            "success_rate_percent": (
                round(100 * counts["successful"] / attempted, 2) if attempted else 0.0
            ),
        }
    return output


@router.get("/diagnostics")
def gmail_diagnostics(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    jobs = db.query(ImportJob).filter(
        ImportJob.household_id == ctx.household.id,
        ImportJob.source == "email",
    ).all()
    status_counts = Counter(job.status for job in jobs)
    rejection_counts = Counter()
    provider_counts = Counter()
    recoverable = 0
    for job in jobs:
        result = job.result or {}
        sender = str(result.get("sender") or "")
        address = parseaddr(sender)[1]
        domain = address.rsplit("@", 1)[-1].lower() if "@" in address else "unknown"
        provider_counts[domain] += 1
        if job.status == "rejected":
            rejection = result.get("rejection") or {}
            rejection_counts[str(rejection.get("category") or "unclassified")] += 1
            if result.get("provider") == "gmail" and result.get("message_id"):
                recoverable += 1
    return {
        "totals": {
            "all": len(jobs),
            "pending_review": status_counts["pending_review"],
            "rejected": status_counts["rejected"],
            "ignored": status_counts["ignored"],
            "approved": status_counts["approved"],
            "recoverable_rejected": recoverable,
        },
        "rejections_by_category": dict(sorted(rejection_counts.items())),
        "messages_by_sender_domain": dict(sorted(provider_counts.items())),
        "provider_performance": _provider_performance(jobs),
    }


@router.post("/reprocess/preview")
def preview_gmail_reprocessing(
    payload: ReprocessBody,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    if (
        payload.received_from
        and payload.received_to
        and payload.received_from > payload.received_to
    ):
        raise HTTPException(
            status_code=422,
            detail="received_from must be on or before received_to.",
        )
    candidates = _fetch_candidates(db, ctx.household.id, payload)
    outcomes = Counter()
    samples = []
    for job, message, row, category, reason in candidates:
        if row is not None:
            duplicate = _is_duplicate(db, ctx.household.id, row.external_id, job)
            outcome = "duplicate" if duplicate else "recoverable"
        else:
            outcome = category or "unavailable"
        outcomes[outcome] += 1
        samples.append({
            "import_job_id": str(job.id),
            "sender": safe_sender_label(
                (message or {}).get("from") or (job.result or {}).get("sender") or ""
            ),
            "subject": (message or {}).get("subject") or job.filename,
            "outcome": outcome,
            "reason": reason,
            "amount": str(row.amount) if row else None,
            "currency": row.currency if row else None,
            "direction": row.type if row else None,
            "date": row.date.isoformat() if row else None,
        })
    return {
        "dry_run": True,
        "scanned": len(candidates),
        "outcomes": dict(outcomes),
        "items": samples,
    }


@router.post("/reprocess")
def reprocess_gmail_rejections(
    payload: ReprocessBody,
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
    db: Session = Depends(get_db),
):
    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true after reviewing the dry-run preview.",
        )
    if (
        payload.received_from
        and payload.received_to
        and payload.received_from > payload.received_to
    ):
        raise HTTPException(
            status_code=422,
            detail="received_from must be on or before received_to.",
        )
    candidates = _fetch_candidates(db, ctx.household.id, payload)
    counts = Counter()
    for job, message, row, category, reason in candidates:
        if row is None and category == "non_transaction":
            result = dict(job.result or {})
            intent = classify_bank_alert_intent(
                (message or {}).get("subject", ""),
                (message or {}).get("body", ""),
            )
            result["intent"] = intent
            result["rejection"] = {
                "category": "non_transaction",
                "reason": "Reprocessing classified this message as a non-transaction email.",
            }
            result["reprocessing"] = {
                "attempted_at": datetime.now(UTC).isoformat(),
                "outcome": "ignored",
            }
            job.result = result
            job.status = "ignored"
            job.error_count = 0
            db.add(job)
            counts["ignored"] += 1
            continue
        if row is None:
            result = dict(job.result or {})
            result["rejection"] = {
                "category": category or "unavailable",
                "reason": reason or "Unable to recover this message.",
            }
            result["reprocessing"] = {
                "attempted_at": datetime.now(UTC).isoformat(),
                "outcome": "still_rejected",
            }
            job.result = result
            job.error_count = 1
            db.add(job)
            counts["still_rejected"] += 1
            continue
        if _is_duplicate(db, ctx.household.id, row.external_id, job):
            result = dict(job.result or {})
            result["reprocessing"] = {
                "attempted_at": datetime.now(UTC).isoformat(),
                "outcome": "duplicate",
            }
            result["rejection"] = {
                "category": "duplicate",
                "reason": "An equivalent transaction is already recorded or awaiting review.",
            }
            job.result = result
            job.status = "ignored"
            job.error_count = 0
            db.add(job)
            counts["duplicates"] += 1
            continue
        row, suggested, intelligence = enrich_bank_alert(
            db, ctx.household.id, row, sender=message["from"], provider="gmail",
            provider_event_id=message.get("message_id"), sender_verified=True,
            classification_context=message.get("body", ""),
        )
        result = dict(job.result or {})
        result.update({
            "sender": safe_sender_label(message["from"]),
            "subject": message["subject"][:200],
            "provider": "gmail",
            "institution": identify_email_provider(message["from"]),
            "reference": extract_transaction_reference(
                " ".join((message["subject"], message["body"])), message["from"]
            ),
            "received_at": result.get("received_at"),
            "processed_at": datetime.now(UTC).isoformat(),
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
                "merchant": row.merchant, "category_name": row.category_name,
            }],
            "reprocessing": {"attempted_at": datetime.now(UTC).isoformat(), "outcome": "recovered"},
        })
        result.pop("rejection", None)
        result.pop("errors", None)
        job.result = result
        job.status = "pending_review"
        job.error_count = 0
        db.add(job)
        # Make this recovered identity visible to duplicate checks for later
        # rejected jobs in the same bounded recovery batch.
        db.flush()
        counts["recovered"] += 1
    db.commit()
    return {"dry_run": False, "scanned": len(candidates), **dict(counts)}


@router.get("/providers")
def gmail_provider_allowlist(
    ctx: HouseholdContext = Depends(require_roles("owner", "partner")),
):
    configured = get_settings().gmail_sender_domain_list
    return {
        "configured_sender_domains": configured,
        "required_provider_domains": [
            "opay-nigeria.com", "ubagroup.com", "gtbank.com",
            "zenithbank.com", "accessbankplc.com", "piggyvest.com",
        ],
        "missing_provider_domains": sorted(set([
            "opay-nigeria.com", "ubagroup.com", "gtbank.com",
            "zenithbank.com", "accessbankplc.com", "piggyvest.com",
        ]) - set(configured)),
    }
