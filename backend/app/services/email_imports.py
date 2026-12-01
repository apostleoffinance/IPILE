"""Conservative parser for forwarded bank transaction alert emails."""

from __future__ import annotations

import hashlib
import re
from decimal import Decimal
from email.utils import parsedate_to_datetime

from app.money import quantize_money
from app.services.import_adapters import ImportRow

_CURRENCY_CODES = (
    "AED|AUD|BRL|CAD|CHF|CNY|CZK|DKK|EUR|GBP|GHS|HKD|HUF|IDR|ILS|INR|ISK|JPY|KES|KRW|"
    "MXN|MYR|NOK|NZD|PHP|PLN|RON|RWF|SAR|SEK|SGD|THB|TRY|TWD|UAH|USD|VND|ZAR|NGN"
)
_AMOUNT = re.compile(
    rf"(?:(?P<code>\b(?:{_CURRENCY_CODES})\b)\s*|"
    r"(?P<symbol>₦|£|€|₹|₵|د.إ|R\$)\s*|(?P<dollar>\$)\s*)"
    r"(?P<amount>[0-9][0-9,]*(?:\.\d{1,2})?)",
    re.IGNORECASE,
)
_SYMBOL_CURRENCIES = {"₦": "NGN", "£": "GBP", "€": "EUR", "₹": "INR", "₵": "GHS", "R$": "BRL"}
_DATE = re.compile(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})\b")
_REFERENCE = re.compile(
    r"(?:reference|ref|session\s?id|transaction\s?id)\s*[:#-]?\s*([A-Z0-9/-]{5,})",
    re.IGNORECASE,
)


def _sender_domain(sender: str) -> str:
    address = sender.strip().lower()
    if "<" in address and ">" in address:
        address = address.rsplit("<", 1)[-1].split(">", 1)[0]
    return address.rsplit("@", 1)[-1].strip()


def classify_bank_alert_rejection(reason: str) -> str:
    """Return a stable, privacy-safe rejection category for UI diagnostics."""
    value = reason.lower()
    if any(term in value for term in ("amount", "currency amount", "transaction amount")):
        return "amount"
    if "date" in value or "time" in value:
        return "date"
    if any(term in value for term in ("debit", "credit", "direction", "transaction type")):
        return "transaction_direction"
    if "currency" in value:
        return "currency"
    if any(term in value for term in ("sender", "dmarc", "authentication", "allowlist")):
        return "sender_authentication"
    return "unsupported_format"


def _extract_labeled_amount(text: str):
    # Bank templates often include both transaction and available/cleared balances.
    # Prefer an explicitly labelled transaction amount and never mistake a balance
    # for the transaction itself.
    patterns = (
        r"(?:transaction\s+amount|amount\s+(?:debited|credited)|transfer\s+of|"
        r"(?:you(?:r)?\s+)?(?:transfer|payment|purchase)\s+(?:of\s+)?)"
        r"\s*[:\-]?\s*(?:NGN|₦|GHS|₵|USD|\\$)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)",
        r"(?:amount)\s*[:\-]\s*(?:NGN|₦|GHS|₵|USD|\\$)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match
    return None


def _extract_alert_date(text: str, email_date: str | None):
    from app.services.import_adapters import _parse_date

    patterns = (
        r"\b(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b",
        r"\b(\d{4}-\d{2}-\d{2})\b",
        r"\b(\d{1,2}[- ](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[- ,]+\d{4})\b",
        r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            raw = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", match.group(1), flags=re.IGNORECASE)
            for fmt in ("%d-%b-%Y", "%d %b %Y", "%b %d, %Y", "%b %d %Y"):
                try:
                    from datetime import datetime
                    return datetime.strptime(raw, fmt).date()
                except ValueError:
                    pass
            try:
                return _parse_date(raw)
            except (TypeError, ValueError):
                pass
    if email_date:
        try:
            return parsedate_to_datetime(email_date).date()
        except (TypeError, ValueError, OverflowError):
            pass
    raise ValueError("Bank alert date is missing or invalid.")


def parse_bank_alert(
    *,
    sender: str,
    subject: str,
    body: str,
    email_date: str | None = None,
    message_id: str | None = None,
) -> ImportRow:
    """Parse common Nigerian bank email layouts without treating balances as transactions."""
    text = " ".join(part for part in (subject, body) if part)
    lowered = text.lower()

    amount_match = _extract_labeled_amount(text)
    if amount_match:
        amount_text = amount_match.group(1)
        amount = quantize_money(Decimal(amount_text.replace(",", "")))
        context = text[max(0, amount_match.start() - 30):amount_match.end() + 20]
        currency_match = re.search(r"\b(NGN|GHS|USD|GBP|EUR|KES)\b|₦|₵|£|€", context, re.I)
        currency_label = re.search(r"transaction\s+currency\s*[:\-]?\s*([A-Z]{3})", text, re.I)
        currency_code = currency_label.group(1).upper() if currency_label else None
        if not currency_code and currency_match:
            token = currency_match.group(0).upper()
            currency_code = token if len(token) == 3 else _SYMBOL_CURRENCIES.get(token)
    else:
        amount_matches = list(_AMOUNT.finditer(text))
        if len(amount_matches) != 1:
            raise ValueError(\n                "Could not isolate one transaction amount from the alert; "\n                "balance amounts may also be present."\n            )
        amount_match = amount_matches[0]
        amount = quantize_money(Decimal(amount_match.group("amount").replace(",", "")))
        currency_code = (amount_match.group("code") or "").upper() or None
        if not currency_code and amount_match.group("symbol"):
            currency_code = _SYMBOL_CURRENCIES.get(amount_match.group("symbol"))

    if amount <= 0:
        raise ValueError("Transaction amount must be greater than zero.")

    if re.search(
        r"\b(debit alert|debited|withdrawal|purchase|transfer to|was debited|your transfer of)\b",
        lowered,
    ):
        tx_type = "expense"
    elif re.search(
        r"\b(credit alert|credited|deposit received|transfer received|was credited)\b",
        lowered,
    ):
        tx_type = "income"
    else:
        raise ValueError("Could not determine whether this alert is a debit or credit.")

    tx_date = _extract_alert_date(text, email_date)
    reference = _REFERENCE.search(text)
    description = subject.strip() or "Bank alert"
    if reference:
        external_id = f"bankref:{_sender_domain(sender)}:{reference.group(1).upper()}"
    else:
        normalized = " ".join(text.lower().split())
        fingerprint = "|".join((\n            _sender_domain(sender), tx_date.isoformat(), tx_type, str(amount), normalized\n        ))
        external_id = "alert:" + hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()

    return ImportRow(
        date=tx_date,
        amount=amount,
        type=tx_type,
        description=description[:500],
        external_id=external_id[:200],
        merchant=_sender_domain(sender)[:200],
        currency=currency_code,
    )



def apply_alert_automation(db, household, job, row, account):
    """Auto-post only a verified alert with an exact account and currency match."""
    mode = (household.settings or {}).get("bank_alert_automation_mode", "review_everything")
    if mode == "review_everything" or account is None or not row.currency:
        return False
    if mode not in {"auto_trusted", "full_automation"}:
        return False
    if account.currency.upper() != row.currency.upper():
        return False
    intelligence = job.result.get("intelligence") or {}
    # A verified sender and explicit account/currency match are mandatory;
    # the confidence threshold is an additional safety gate, never a replacement.
    if (
        intelligence.get("sender_verified") is not True
        or int(intelligence.get("confidence_score") or 0) < 90
        or intelligence.get("account_match") != "exact_institution"
    ):
        return False

    from app.services.imports import apply_import_rows

    applied = apply_import_rows(
        db,
        household,
        account,
        [row],
        source="email",
        filename=job.filename,
    )
    job.status = "approved"
    job.created_count = applied.created_count
    job.skipped_count = applied.skipped_count
    job.error_count = applied.error_count
    job.result = {
        **job.result,
        "auto_posted": True,
        "automation_mode": mode,
        "errors": applied.result.get("errors", []),
    }
    db.delete(applied)
    db.add(job)
    return True
