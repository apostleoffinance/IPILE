"""Privacy boundary for all AI-bound household context.

Only structured, allowlisted context produced by the Financial Context Engine may
cross this boundary. Raw ORM objects, credentials, identifiers and free-form
ledger descriptions are never accepted as provider context.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.api.deps import READ_ROLES

ALLOWED_INTENTS = frozenset({
    "financial_question",
    "transaction_draft",
    "allocation_preview",
})
ALLOWED_SECTIONS = frozenset({
    "summary",
    "budgets",
    "obligations",
    "savings_goals",
    "allocations",
    "accounts",
    "categories",
})
INTENT_SECTIONS = {
    "financial_question": ALLOWED_SECTIONS,
    "transaction_draft": frozenset({"summary", "accounts", "categories", "budgets", "obligations"}),
    "allocation_preview": frozenset(
        {"summary", "budgets", "obligations", "savings_goals", "allocations"}
    ),
}
SENSITIVE_KEYS = frozenset({
    "account_id", "account_number", "beneficiary_name", "description", "email",
    "household_id", "member_id", "merchant", "password", "phone", "secret",
    "token", "user_id", "destination_id", "income_source_id", "credential",
    "authorization", "api_key", "access_token", "refresh_token", "session_token",
    "csrf_token", "bank_account", "phone_number", "iban", "routing_number",
    "password_hash", "cookie", "auth", "bank_account_number", "card_number",
    "client_id", "client_secret", "private_key", "secret_key",
    "authorization_header", "set_cookie", "session",
})
EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
UUID_RE = re.compile(
    r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b"
)
LONG_DIGIT_RE = re.compile(r"(?<!\d)\d{10,18}(?!\d)")
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}(?:[\s().-]*\d){7,14}"
    r"|0\d{2,3}(?:[\s().-]*\d{3,4}){2,3})(?!\w)"
)
BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")


class PrivacyPolicyError(ValueError):
    """Raised when a context request exceeds the caller's allowed scope."""


@dataclass(frozen=True)
class PrivacyDecision:
    allowed: bool
    role: str
    scope: str
    allowed_sections: frozenset[str]
    read_only: bool


def authorize_context(
    *, role: str, intent: str, requested_sections: set[str] | frozenset[str] | None = None
) -> PrivacyDecision:
    """Apply a fixed server-side policy; message content cannot grant permissions."""
    if role not in READ_ROLES:
        raise PrivacyPolicyError("This household role cannot access financial context.")
    if intent not in ALLOWED_INTENTS:
        raise PrivacyPolicyError("Unsupported assistant intent.")
    requested = set(requested_sections or {"summary"})
    unknown = requested - ALLOWED_SECTIONS
    if unknown:
        raise PrivacyPolicyError("One or more requested context sections are not supported.")
    disallowed = requested - INTENT_SECTIONS[intent]
    if disallowed:
        raise PrivacyPolicyError("One or more context sections are not allowed for this intent.")
    # Members receive only records visible through the existing account/transaction
    # visibility rules. Viewer/advisor contexts are shared-only and always read-only.
    scope = "household" if role in {"owner", "partner"} else (
        "member_visible" if role == "member" else "shared_only"
    )
    return PrivacyDecision(
        allowed=True,
        role=role,
        scope=scope,
        allowed_sections=frozenset(requested),
        # Phase 2 exposes context only; no role receives write-capable context.
        read_only=True,
    )


def _normalize_sensitive_key(key: Any) -> str:
    """Normalize snake_case, camelCase and punctuation variants before filtering."""
    text = str(key)
    # Split acronym-to-word boundaries (APIKey) and ordinary camelCase (clientSecret).
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def sanitize_provider_context(value: Any) -> Any:
    """Recursively remove identifiers/secrets and redact accidental PII.

    The Financial Context Engine is the primary minimisation control. This
    second pass is deliberately deny-by-default for sensitive field names.
    """
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, child in value.items():
            normalized = _normalize_sensitive_key(key)
            if (
                normalized in SENSITIVE_KEYS
                or normalized == "id"
                or normalized.endswith(
                    (
                        "_id", "_secret", "_key", "_token", "_credential",
                        "_description", "_memo", "_narration", "_note", "_notes",
                    )
                )
            ):
                continue
            cleaned[str(key)] = sanitize_provider_context(child)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [sanitize_provider_context(item) for item in value]
    if isinstance(value, str):
        text = EMAIL_RE.sub("[redacted-email]", value)
        text = UUID_RE.sub("[redacted-id]", text)
        text = PHONE_RE.sub("[redacted-phone]", text)
        text = LONG_DIGIT_RE.sub("[redacted-number]", text)
        return BEARER_RE.sub("Bearer [redacted]", text)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    # Decimal/date/UUID values should be explicitly serialised by the context
    # engine. Unknown objects are excluded rather than stringified.
    return None


def provider_context_allowed(settings) -> bool:
    """Fail closed unless every independent provider/privacy/context gate is enabled."""
    return bool(
        getattr(settings, "ai_external_provider_enabled", False)
        and getattr(settings, "ai_privacy_gateway_enabled", False)
        and getattr(settings, "ai_financial_context_enabled", False)
    )
