"""Request-level idempotency for financial mutations.

A key is scoped to a household and authenticated user. The request hash prevents
accidental reuse of a key for a different operation. The idempotency row and
financial effect are committed in the same database transaction.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.idempotency import IdempotencyRecord

_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


def _canonical_hash(method: str, path: str, payload: Any) -> str:
    serialized = json.dumps(
        {"method": method.upper(), "path": path, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def claim_idempotency(
    db: Session,
    *,
    household_id: UUID,
    user_id: UUID,
    key: str,
    method: str,
    path: str,
    payload: Any,
) -> tuple[IdempotencyRecord | None, dict | None, int | None]:
    """Claim a key, or return the completed response to replay.

    The API requires a client-generated key for every manual ledger write.
    """
    key = key.strip()
    if not _KEY_PATTERN.fullmatch(key):
        raise HTTPException(
            status_code=400,
            detail="Idempotency-Key must contain 8–128 safe characters.",
        )

    digest = _canonical_hash(method, path, payload)
    record = IdempotencyRecord(
        household_id=household_id,
        user_id=user_id,
        key=key,
        request_hash=digest,
        method=method.upper(),
        path=path,
        status="processing",
    )
    try:
        # Isolate the unique-key race in a savepoint. On PostgreSQL, a
        # concurrent insert waits for the winner to commit or roll back.
        with db.begin_nested():
            db.add(record)
            db.flush()
        return record, None, None
    except IntegrityError:
        existing = (
            db.query(IdempotencyRecord)
            .filter(
                IdempotencyRecord.household_id == household_id,
                IdempotencyRecord.user_id == user_id,
                IdempotencyRecord.key == key,
            )
            .first()
        )
        if existing is None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "This request is already being processed. "
                    "Retry with the same Idempotency-Key."
                ),
                headers={"Retry-After": "1"},
            )
        if existing.request_hash != digest:
            raise HTTPException(
                status_code=409,
                detail=(
                    "This Idempotency-Key was already used for a different request. "
                    "Start a new request with a new key."
                ),
            )
        if existing.status != "completed" or existing.response_body is None:
            raise HTTPException(
                status_code=409,
                detail="This request is still processing. Retry with the same Idempotency-Key.",
                headers={"Retry-After": "1"},
            )
        return None, existing.response_body, existing.response_status or 200


def complete_idempotency(
    record: IdempotencyRecord | None,
    *,
    status_code: int,
    response_body: dict,
) -> None:
    if record is None:
        return
    record.status = "completed"
    record.response_status = status_code
    record.response_body = response_body
    record.completed_at = datetime.now(UTC)
