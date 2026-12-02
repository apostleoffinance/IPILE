"""Provider-neutral parsing and review safeguards for financial alert emails."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime

from app.money import quantize_money
from app.services.import_adapters import ImportRow, _parse_date

_CURRENCY_CODES = (
    "AED|ARS|AUD|BDT|BHD|BRL|CAD|CHF|CLP|CNY|COP|CZK|DKK|DZD|EGP|EUR|GBP|GHS|"
    "HKD|HUF|IDR|ILS|INR|IQD|ISK|JOD|JPY|KES|KRW|KWD|LKR|MAD|MXN|MYR|NGN|NOK|"
    "NPR|NZD|OMR|PEN|PHP|PKR|PLN|QAR|RON|RSD|RUB|RWF|SAR|SEK|SGD|THB|TND|TRY|"
    "TWD|TZS|UAH|UGX|USD|VND|XAF|XOF|ZAR|ZMW"
)
_CURRENCY_PATTERN = rf"(?:{_CURRENCY_CODES})"
_SYMBOL_CURRENCIES = {
    "₦": "NGN", "£": "GBP", "€": "EUR", "₹": "INR", "₵": "GHS",
    "د.إ": "AED", "R$": "BRL", "₱": "PHP", "¥": None, "$": None,
}
_AMOUNT_TOKEN = re.compile(
    rf"(?:(?P<code>\b{_CURRENCY_PATTERN}\b)\s*|"
    r"(?P<symbol>₦|£|€|₹|₵|د\.إ|R\$|₱|¥|\$)\s*)?"
    r"(?P<amount>\(?-?[0-9][0-9,]*(?:\.[0-9]{1,4})?\)?)"
    r"(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_REFERENCE = re.compile(
    r"\b(?:retrieval\s+reference(?:\s+number)?|transaction\s+reference|"
    r"payment\s+reference|bank\s+reference|reference\s+number|"
    r"transaction\s?(?:id|no\.?|number)|payment\s?id|"
    r"reference|ref(?:erence)?|session\s?id|rrn|stan|receipt\s?no\.?)"
    r"\s*(?:[:#-]\s*|\s+)([A-Z0-9][A-Z0-9/-]{4,})\b",
    re.IGNORECASE,
)
_DATE_PATTERNS = (
    r"\b(\d{4}-\d{1,2}-\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?)\b",
    r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?)\b",
    r"\b(\d{1,2}[- ](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[- ,]+"
    r"\d{4}(?:[ T]+\d{1,2}:\d{2}(?::\d{2})?)?)\b",
    r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+"
    r"\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}(?:[ T]+\d{1,2}:\d{2}(?::\d{2})?)?)\b",
)
_TRANSACTION_LABEL = re.compile(
    r"\b(transaction\s+amount|amount\s+(?:debited|credited|sent|received|paid)|"
    r"transfer\s+of|(?:your\s+)?(?:transfer|payment|purchase|withdrawal|deposit)\s+of|"
    r"amount)\b",
    re.IGNORECASE,
)
_NON_TRANSACTION_CONTEXT = re.compile(
    r"\b(available|ledger|cleared|closing|opening|current|remaining|running|"
    r"account|wallet|previous|new)\s+(?:account\s+)?balance\b|"
    r"\b(balance|limit|fee|charge|vat|tax|cashback|reward|points)\b",
    re.IGNORECASE,
)
_DEBIT = re.compile(
    r"\b(debit(?:ed)?|withdraw(?:n|al)?|spent|purchase|paid|sent|outgoing|"
    r"payment\s+(?:to|of)|transfer\s+(?:to|of)|your\s+transfer|cash\s+out|pos\s+transaction|"
    r"was\s+deducted|deducted|charged)\b",
    re.IGNORECASE,
)
_CREDIT = re.compile(
    r"\b(credit(?:ed)?|received|deposit(?:ed)?|inward|incoming|"
    r"transfer\s+from|payment\s+from|refund(?:ed)?|reversal|"
    r"cash\s+in|salary\s+received|(?:has\s+been|was)\s+added)\b",
    re.IGNORECASE,
)


_PROVIDER_DOMAINS = {
    "opay-nigeria.com": "opay", "ubagroup.com": "uba",
    "gtbank.com": "gtbank", "zenithbank.com": "zenith",
    "accessbankplc.com": "access_bank", "piggyvest.com": "piggyvest",
}


def identify_email_provider(sender: str) -> str:
    """Resolve a sender to a known institution using exact/subdomain matching."""
    domain = _sender_domain(sender)
    for trusted_domain, provider in _PROVIDER_DOMAINS.items():
        if domain == trusted_domain or domain.endswith("." + trusted_domain):
            return provider
    return "other"


def safe_sender_label(sender: str) -> str:
    """Retain provider context without storing the sender's personal mailbox."""
    domain = _sender_domain(sender)
    provider = identify_email_provider(sender)
    if provider != "other":
        return f"{provider} ({domain})"
    return f"unverified ({domain or 'unknown'})"


def extract_transaction_reference(text: str, sender: str = "") -> str | None:
    """Extract an explicitly labelled reference; allow PiggyVest's bracketed ID."""
    match = _REFERENCE.search(text)
    if match:
        value = re.sub(r"[^A-Z0-9/-]", "", match.group(1).upper())
        return value[:100] or None
    if identify_email_provider(sender) == "piggyvest":
        match = re.search(r"\[([A-Z0-9]+(?:-[A-Z0-9]+){2,})\]", text, re.I)
        if match:
            return match.group(1).upper()[:100]
    return None


def _sender_domain(sender: str) -> str:
    value = sender.strip().lower()
    if "<" in value and ">" in value:
        value = value.rsplit("<", 1)[-1].split(">", 1)[0]
    return value.rsplit("@", 1)[-1].strip()



def classify_bank_alert_intent(subject: str, body: str) -> str:
    """Classify email intent before transaction extraction.

    Returns transaction_alert, statement, marketing, account_notification,
    or unknown_financial. This is deliberately sender-agnostic: trusted sender
    domains authenticate the source, not the purpose of an individual email.
    """
    subject_text = " ".join(subject.lower().split())
    content = " ".join((subject + " " + body).lower().split())

    if re.search(
        r"\b(statement|account statement|monthly statement|e-statement|"
        r"statement of account)\b",
        subject_text,
    ):
        return "statement"

    if re.search(
        r"\b(cashback|discount|promotional offer|special offer|newsletter|"
        r"register for|join us live|learning series|don't save all your money|"
        r"your .* plans shouldn't wait|today.?s fx rate|fx rate for .* transactions)\b",
        subject_text,
    ):
        return "marketing"

    if re.search(
        r"\b(inactive account|secure your account|account security|"
        r"verify your account|password|one.?time password|otp|"
        r"account update|profile update)\b",
        subject_text,
    ):
        return "account_notification"

    transaction_subject = re.search(
        r"\b(debit(?:ed)?|credit(?:ed)?|transfer successful|"
        r"transaction (?:alert|notification)|debit alert|credit alert|"
        r"money received|payment successful|purchase notification)\b",
        subject_text,
    )
    transaction_body = re.search(
        r"\b(account was debited|account was credited|amount debited|"
        r"amount credited|transaction amount|transfer of|you received|"
        r"has been added to your .*wallet|deposit successful|withdrawal successful|"
        r"(?:a )?(?:debit|credit) transaction occurred)\b",
        content,
    )
    if transaction_subject or transaction_body:
        return "transaction_alert"

    return "unknown_financial"

def classify_bank_alert_rejection(reason: str) -> str:
    """Map parser failures to stable, non-sensitive UI categories."""
    value = reason.lower()
    if "amount" in value or "unambiguous" in value:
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


def _parse_amount_value(raw: str) -> Decimal:
    cleaned = raw.replace(",", "").strip()
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    return quantize_money(Decimal(cleaned))


def _currency_from_context(text: str, start: int, end: int, token: re.Match[str]) -> str | None:
    # A transaction-level currency field is authoritative, but it must be
    # unique. Conflicting fields must never be silently resolved by taking
    # whichever currency happens to appear first in the email.
    transaction_currencies = {
        match.group(1).upper()
        for match in re.finditer(
            rf"transaction\s+currency\s*[:=|\-]?\s*({_CURRENCY_PATTERN})\b",
            text,
            re.I,
        )
    }
    if len(transaction_currencies) > 1:
        raise ValueError("Alert contains conflicting transaction currency indicators.")
    labelled_currency = next(iter(transaction_currencies), None)

    explicit = token.group("code")
    if explicit:
        explicit = explicit.upper()
        if labelled_currency and explicit != labelled_currency:
            raise ValueError(
                "Transaction amount currency conflicts with transaction currency field."
            )
        return explicit
    symbol = token.group("symbol")
    if symbol:
        symbol_currency = _SYMBOL_CURRENCIES.get(symbol)
        if labelled_currency and symbol_currency and symbol_currency != labelled_currency:
            raise ValueError(
                "Transaction amount currency conflicts with transaction currency field."
            )
        return symbol_currency or labelled_currency
    if labelled_currency:
        return labelled_currency

    # Fall back only to currency evidence local to this amount, never the
    # first currency anywhere in a broad window that may include a balance.
    field_context = text[max(0, start - 80):min(len(text), end + 80)]
    nearby = re.search(rf"\b{_CURRENCY_PATTERN}\b|₦|£|€|₹|₵|د\.إ|R\$|₱|¥|\$", field_context, re.I)
    if nearby:
        value = nearby.group(0)
        return value.upper() if len(value) == 3 else _SYMBOL_CURRENCIES.get(value)
    return None


def _extract_amount(text: str, sender: str = "") -> tuple[Decimal, str | None, float]:
    """Select the transaction amount while excluding other monetary fields.

    Explicit transaction fields outrank narrative amounts, which outrank a
    currency-only fallback. Non-transaction fields are excluded using their
    local field context so balances, fees and rewards cannot win by proximity.
    """

    # GTBank GeNS has a stable, explicit "Amount" table row. Treat that row
    # as the sole source of transaction value; never infer it from the subject
    # or from nearby current/available balances.
    is_gtbank_gens = identify_email_provider(sender) == "gtbank" and re.search(
        r"\b(?:value\s+date|GeNS)\b", text, re.I
    )
    if is_gtbank_gens:
        gtbank_amount_pattern = re.compile(
            rf"(?im)(?:^|[|\n])\s*amount\s*(?:[|:=\-]\s*)+"
            rf"(?:(?P<code>{_CURRENCY_PATTERN})\s*|"
            r"(?P<symbol>₦|£|€|₹|₵|د\.إ|R\$|₱|¥|\$)\s*)?"
            r"(?P<amount>\d[\d,]*(?:\.\d{1,2})?)\b"
        )
        gtbank_amounts = list(gtbank_amount_pattern.finditer(text))
        if len(gtbank_amounts) != 1:
            raise ValueError(
                "GTBank alert must contain exactly one labelled transaction Amount field."
            )
        match = gtbank_amounts[0]
        amount = _parse_amount_value(match.group("amount"))
        if amount <= 0:
            raise ValueError("GTBank transaction Amount must be greater than zero.")
        currency = _currency_from_context(text, match.start(), match.end(), match)
        return amount, currency, 1.0
    excluded: list[tuple[int, int]] = []
    for pattern in _DATE_PATTERNS:
        excluded.extend((m.start(), m.end()) for m in re.finditer(pattern, text, re.I))
    excluded.extend((m.start(), m.end()) for m in _REFERENCE.finditer(text))

    candidates: list[tuple[int, int, Decimal, str | None, float]] = []
    explicit_transaction_label = re.compile(
        r"\b(transaction\s+amount|amount\s+(?:debited|credited|sent|received|paid)|"
        r"transaction\s+total|total\s+(?:debited|credited|paid))\b",
        re.I,
    )
    narrative_transaction_label = re.compile(
        r"\b(?:transfer|payment|purchase|withdrawal|deposit|card\s+payment)\s+of\b",
        re.I,
    )
    generic_amount_label = re.compile(
        rf"\bamount\b(?:\s*[|:=\-]\s*)*(?:{_CURRENCY_PATTERN}\s*)?$", re.I
    )
    non_transaction_label = re.compile(
        r"\b(?:available|ledger|cleared|closing|opening|current|remaining|running|"
        r"account|wallet|previous|new)\s+(?:account\s+)?balance\s*(?:(?:is|of)\s+|[:=-]\s*)?$|"
        r"\b(?:balance|available\s+amount|cleared\s+amount|ledger\s+amount|"
        r"limit|fee|fees|charge|charges|vat|tax|cashback|reward|rewards|"
        r"interest|commission|points|bonus)\s*(?:(?:is|of)\s+|[:=-]\s*)?$",
        re.I,
    )

    for match in _AMOUNT_TOKEN.finditer(text):
        start, end = match.span()
        if start > 0 and text[start - 1].isalnum():
            continue
        if any(start < stop and end > begin for begin, stop in excluded):
            continue

        # HTML extraction preserves table rows as lines. For plain-text alerts,
        # sentence and semicolon boundaries provide a conservative field scope.
        before = text[max(0, start - 180):start]
        # Provider MIME text parts often place each table cell on its own line.
        # Keep adjacent lines in scope so labels such as "Transaction Amount",
        # "Amount :", and "Your transfer of" remain associated with the value.
        # Sentence and semicolon boundaries still prevent unrelated paragraphs
        # from leaking into the candidate's field context.
        field_prefix = re.split(r"[;]|(?<=[.!?])\s+", before)[-1][-240:]
        field_markers = list(re.finditer(
            r"\b(?:transaction\s+(?:currency|narration|description|remarks|reference|date|time|status)|"
            r"date\s+and\s+time|(?:available|cleared|ledger|current|opening|closing)\s+balance)\b",
            field_prefix,
            re.I,
        ))
        if field_markers:
            last_marker = field_markers[-1]
            if "balance" in last_marker.group(0).lower():
                continue
            field_prefix = field_prefix[last_marker.end():]
        if non_transaction_label.search(field_prefix):
            continue

        explicit = explicit_transaction_label.search(field_prefix)
        narrative = narrative_transaction_label.search(field_prefix)
        generic = generic_amount_label.search(field_prefix)

        raw = match.group("amount")
        try:
            amount = _parse_amount_value(raw)
        except Exception:
            continue
        if amount <= 0:
            continue

        # Bare numeric values are accepted only when explicitly attached to
        # an amount field or transaction narrative. Currency-bearing values
        # retain a lower-confidence fallback for terse provider alerts.
        if not (match.group("code") or match.group("symbol")) and not (
            explicit or narrative or generic
        ):
            continue

        if explicit:
            confidence = 1.0
        elif narrative:
            confidence = 0.97
        elif generic:
            confidence = 0.92
        else:
            confidence = 0.90

        currency = _currency_from_context(text, start, end, match)
        candidates.append((start, end, amount, currency, confidence))

    if not candidates:
        raise ValueError("Could not identify a transaction amount in this alert.")

    strongest_confidence = max(item[4] for item in candidates)
    strongest = [item for item in candidates if item[4] == strongest_confidence]
    values = {(item[2], item[3]) for item in strongest}
    if len(values) != 1:
        raise ValueError(
            "Alert must contain exactly one unambiguous transaction amount; "
            "it may include multiple payments or balance amounts."
        )
    chosen = strongest[0]
    return chosen[2], chosen[3], chosen[4]

def _extract_direction(text: str, sender: str = "") -> str:
    """Resolve direction from transaction-level evidence, excluding narration/footer prose."""
    provider = identify_email_provider(sender)
    descriptive_labels = re.compile(
        r"(?im)(?:^|[|;]|\n|\.\s+)\s*(?:transaction\s+)?"
        r"(?:narration|description|merchant\s+details|beneficiary\s+details|"
        r"remarks|purpose)\s*(?:[:=|\-])"
    )
    next_field_labels = re.compile(
        r"(?im)(?:^|[|;]|\n)\s*(?:transaction\s+(?:type|amount|currency|date|id|no\.?)|"
        r"date\s+and\s+time|value\s+date|reference|current\s+balance|"
        r"available\s+balance|ledger\s+balance)\s*(?:[:=|\-]|\s+)"
    )
    spans: list[tuple[int, int]] = []
    for label in descriptive_labels.finditer(text):
        next_field = next_field_labels.search(text, label.end())
        spans.append((label.start(), next_field.start() if next_field else len(text)))

    chars = list(text)
    for begin, finish in spans:
        for index in range(begin, finish):
            if chars[index] not in "\r\n":
                chars[index] = " "
    operational_text = "".join(chars)
    subject = text.splitlines()[0] if text.splitlines() else ""
    signals: list[str] = []

    def add(value: str) -> None:
        signals.append("expense" if value.lower() == "debit" else "income")

    # Structured type fields may be serialized with punctuation, whitespace,
    # HTML table separators, or a value on the following line.
    type_pattern = (
        r"(?im)(?:^|[|;])\s*transaction\s+type\s*"
        r"(?:[:=|\-]\s*|\s+)(debit|credit)(?:\s+alert)?\b"
    )
    for match in re.finditer(type_pattern, operational_text):
        add(match.group(1))

    # Explicit subject classifications are authoritative for bank alerts.
    subject_match = re.search(r"(?i)\b(debit|credit)\s+alert\b", subject)
    if subject_match:
        add(subject_match.group(1))

    if provider == "uba":
        subject_match = re.search(
            r"(?i)\bUBA\s+(DEBIT|CREDIT)\s+Transaction\s+Notification\b",
            subject,
        )
        if subject_match:
            add(subject_match.group(1))

    if provider == "gtbank":
        for match in re.finditer(
            r"(?i)\b(?:a\s+)?(debit|credit)\s+transaction\s+occurred\b",
            operational_text,
        ):
            add(match.group(1))
        subject_match = re.search(r"(?i)\[(debit|credit)\s*:", subject)
        if subject_match:
            add(subject_match.group(1))

    if provider == "opay":
        if re.search(r"(?i)\byour\s+transfer\s+of\b", operational_text):
            signals.append("expense")
        if re.search(
            r"(?i)\b(?:you\s+have\s+received|money\s+received|"
            r"your\s+wallet\s+has\s+been\s+credited)\b",
            operational_text,
        ):
            signals.append("income")

    # Explicit account movements are collected even when a provider rule or
    # subject already supplied a direction, so contradictory evidence fails closed.
    debit_patterns = (
        r"\b(?:your\s+)?account\s+(?:was\s+|has\s+been\s+)?debited\b",
        r"\bamount\s+debited\b",
        r"\bdebit\s+transaction\s+occurred\b",
        r"\bwithdrawal\s+successful\b",
        r"\bpurchase\s+successful\b",
        r"\b(?:your\s+)?(?:card\s+)?payment\s+of\b.{0,100}\b(?:successful|completed)\b",
        r"\boutgoing\s+transfer\b",
        r"\byour\s+transfer\s+of\b.{0,100}\bis\s+successful\b",
    )
    credit_patterns = (
        r"\b(?:your\s+)?account\s+(?:was\s+|has\s+been\s+)?credited\b",
        r"\baccount\s+received\b",
        r"\bamount\s+credited\b",
        r"\b(?:and\s+then\s+|then\s+)credited\b",
        r"\bcredit\s+transaction\s+occurred\b",
        r"\byou\s+(?:have\s+)?received\s+(?:(?:NGN|USD|GBP|EUR|GHS|KES)\s*|"
        r"[₦£€₹₵$]\s*)?\d[\d,]*(?:\.\d{1,2})?\b",
        r"\byou\s+(?:have\s+)?received\s+(?:a\s+)?(?:payment|transfer|deposit)\b",
        r"\bmoney\s+received\b",
    )
    for pattern in debit_patterns:
        if re.search(pattern, operational_text, re.I):
            signals.append("expense")
    for pattern in credit_patterns:
        if re.search(pattern, operational_text, re.I):
            signals.append("income")

    if provider == "piggyvest" and re.search(
        r"(?i)\bhas\s+been\s+added\s+to\s+your\s+Flex\s+Wallet\b",
        operational_text,
    ):
        signals.append("income")

    resolved = set(signals)
    if len(resolved) > 1:
        raise ValueError(
            "Alert contains conflicting debit and credit transaction direction indicators "
            "(conflicting authoritative signals)."
        )
    if resolved:
        return next(iter(resolved))
    raise ValueError("Could not determine whether this alert is a debit or credit.")

def _extract_alert_date(text: str, email_date: str | None):
    # Prefer explicitly labelled transaction/value dates over dates embedded
    # in narration (e.g. a monthly interest period such as 01-11 to 30-11).
    labelled_date = re.search(
        r"\b(?:value\s+date|date\s+and\s+time|transaction\s+date)(?:\s*[|:=\-]\s*)+"
        r"(\d{4}-\d{1,2}-\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?|"
        r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?|"
        r"\d{1,2}[- ](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[- ,]+"
        r"\d{4}(?:[ T]+\d{1,2}:\d{2}(?::\d{2})?)?|"
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+"
        r"\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}(?:[ T]+\d{1,2}:\d{2}(?::\d{2})?)?)",
        text,
        re.IGNORECASE,
    )
    if labelled_date:
        raw = re.sub(
            r"(\d)(st|nd|rd|th)\b", r"\1", labelled_date.group(1),
            flags=re.IGNORECASE,
        )
        try:
            return _parse_date(raw)
        except (TypeError, ValueError):
            pass

    for pattern in _DATE_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        raw = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", match.group(1), flags=re.IGNORECASE)
        for fmt in ("%d-%b-%Y", "%d %b %Y", "%b %d, %Y", "%b %d %Y"):
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                pass
        try:
            return _parse_date(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("Bank alert transaction date is invalid.") from exc
    if email_date:
        try:
            return parsedate_to_datetime(email_date).date()
        except (TypeError, ValueError, OverflowError):
            pass
    raise ValueError("Bank alert has no transaction date or valid provider message date.")

def _description(subject: str, text: str) -> str:
    labels = (
        r"(?:transaction\s+)?(?:narration|description|details|merchant|beneficiary)"
        r"\s*[:\-]\s*([^\n|;]{3,120})"
    )
    match = re.search(labels, text, re.IGNORECASE)
    value = match.group(1).strip() if match else subject.strip()
    return (value or "Financial transaction alert")[:500]


def parse_bank_alert(
    *,
    sender: str,
    subject: str,
    body: str,
    email_date: str | None = None,
    message_id: str | None = None,
) -> ImportRow:
    """Extract a transaction from common alert structures without bank-specific templates.

    The parser uses semantic labels, transaction language, currency tokens and
    conservative ambiguity checks. Sender identity is not used to infer the
    amount, currency, direction or date.
    """
    # Preserve provider HTML row boundaries; flattening makes labels drift onto
    # neighbouring balances and causes valid UBA/GTBank amounts to be rejected.
    text = "\n".join(part.strip() for part in (subject, body) if part and part.strip())
    if not text.strip():
        raise ValueError("Alert contains no readable transaction content.")

    amount, currency, amount_confidence = _extract_amount(text, sender)
    direction = _extract_direction(text, sender)
    transaction_date = _extract_alert_date(text, email_date)
    sender_domain = _sender_domain(sender)
    reference = extract_transaction_reference(text, sender)
    if reference:
        external_id = f"bankref:{sender_domain}:{reference}"
    else:
        # Message IDs differ across providers and forwards; omit them so the same
        # underlying alert remains deduplicable across ingestion paths.
        normalized = " ".join(text.lower().split())
        fingerprint = "|".join(
            (sender_domain, transaction_date.isoformat(), direction, str(amount), normalized)
        )
        external_id = "alert:" + hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()

    return ImportRow(
        date=transaction_date,
        amount=amount,
        type=direction,
        description=_description(subject, body),
        external_id=external_id[:200],
        merchant=sender_domain[:200] or None,
        currency=currency,
        extraction_confidence=amount_confidence,
        warnings=() if currency else ("Currency was not explicit and requires user confirmation.",),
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
    if (
        intelligence.get("sender_verified") is not True
        or int(intelligence.get("confidence_score") or 0) < 90
        or intelligence.get("account_match") != "exact_institution"
    ):
        return False

    from app.services.imports import apply_import_rows

    applied = apply_import_rows(
        db, household, account, [row], source="email", filename=job.filename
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
