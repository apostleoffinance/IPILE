"""Minimal Gmail API client for read-only bank-alert ingestion."""
from __future__ import annotations

import base64
import re
from email.utils import formatdate
from html.parser import HTMLParser
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_ROOT = "https://gmail.googleapis.com/gmail/v1/users/me"


def _fernet() -> Fernet:
    key = get_settings().gmail_token_encryption_key
    if not key:
        raise RuntimeError(
            "Gmail token encryption is not configured. Set GMAIL_TOKEN_ENCRYPTION_KEY."
        )
    return Fernet(key.encode("ascii"))


def encrypt_refresh_token(token: str) -> str:
    return _fernet().encrypt(token.encode("utf-8")).decode("ascii")


def decrypt_refresh_token(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError("Stored Gmail authorisation cannot be decrypted.") from exc


def authorization_url(state: str) -> str:
    from urllib.parse import urlencode

    settings = get_settings()
    query = urlencode({
        "client_id": settings.gmail_oauth_client_id,
        "redirect_uri": settings.gmail_oauth_redirect_uri,
        "response_type": "code",
        "scope": GMAIL_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    })
    return "https://accounts.google.com/o/oauth2/v2/auth?" + query


def exchange_code(code: str) -> dict[str, Any]:
    settings = get_settings()
    response = httpx.post(
        TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.gmail_oauth_client_id,
            "client_secret": settings.gmail_oauth_client_secret,
            "redirect_uri": settings.gmail_oauth_redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def refresh_access_token(refresh_token: str) -> str:
    settings = get_settings()
    response = httpx.post(
        TOKEN_URL,
        data={
            "client_id": settings.gmail_oauth_client_id,
            "client_secret": settings.gmail_oauth_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    token = payload.get("access_token")
    if not token:
        raise RuntimeError("Google did not return an access token.")
    return str(token)


def gmail_get(access_token: str, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    response = httpx.get(
        f"{API_ROOT}/{path.lstrip('/')}",
        headers={"Authorization": f"Bearer {access_token}"},
        params=params,
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def _decode_body(data: str | None) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")


class _HTMLTextExtractor(HTMLParser):
    """Extract readable text from HTML-only bank alerts without script/style noise."""

    _BLOCK_TAGS = {
        "br", "div", "li", "p", "tr", "table", "h1", "h2", "h3",
    }
    _CELL_TAGS = {"td", "th"}
    _IGNORED_TAGS = {"head", "script", "style"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag in self._IGNORED_TAGS:
            self._ignored_depth += 1
        elif not self._ignored_depth and tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._IGNORED_TAGS and self._ignored_depth:
            self._ignored_depth -= 1
        elif not self._ignored_depth and tag in self._BLOCK_TAGS:
            self.parts.append("\n")
        elif not self._ignored_depth and tag in self._CELL_TAGS:
            self.parts.append(" | ")

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self.parts.append(data)


def _html_to_text(value: str) -> str:
    parser = _HTMLTextExtractor()
    parser.feed(value)
    parser.close()
    lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
    return "\n".join(line for line in lines if line)


def _walk_parts(part: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return plain-text and HTML body parts separately, preferring plain text."""
    mime = str(part.get("mimeType") or "").lower()
    body = part.get("body") if isinstance(part.get("body"), dict) else {}
    plain_parts = [_decode_body(body.get("data"))] if mime == "text/plain" else []
    html_parts = [_html_to_text(_decode_body(body.get("data")))] if mime == "text/html" else []
    for child in part.get("parts") or []:
        if isinstance(child, dict):
            child_plain, child_html = _walk_parts(child)
            plain_parts.extend(child_plain)
            html_parts.extend(child_html)
    return plain_parts, html_parts


def extract_message(message: dict[str, Any]) -> dict[str, str]:
    payload = message.get("payload") if isinstance(message.get("payload"), dict) else {}
    headers: dict[str, str] = {}
    for item in payload.get("headers", []):
        if isinstance(item, dict):
            name = str(item.get("name", "")).lower()
            # Gmail prepends its own authentication result; retain the first
            # occurrence rather than a sender-supplied duplicate header.
            if name and name not in headers:
                headers[name] = str(item.get("value", ""))
    plain_parts, html_parts = _walk_parts(payload)
    # Gmail multipart/alternative messages can contain an empty or boilerplate
    # text/plain part alongside the complete HTML bank alert. Prefer plain text
    # when it contains transaction evidence; otherwise fall back to the HTML
    # representation. Never concatenate both alternatives because that would
    # duplicate amounts and make otherwise valid alerts appear ambiguous.
    plain_text = "\n".join(part.strip() for part in plain_parts if part and part.strip()).strip()
    html_text = "\n".join(part.strip() for part in html_parts if part and part.strip()).strip()

    def has_transaction_evidence(value: str) -> bool:
        return bool(re.search(
            r"\b(transaction\s+amount|amount\s*[:=|]|transfer\s+of|"
            r"debit\s+alert|credit\s+alert|you\s+received|"
            r"has\s+been\s+added|transaction\s+notification)\b|"
            r"[₦£€₹₵]|\b(?:NGN|USD|GBP|EUR)\s*[0-9]",
            value,
            re.IGNORECASE,
        ))

    plain_is_preferred = plain_text and (
        has_transaction_evidence(plain_text) or not has_transaction_evidence(html_text)
    )
    if plain_is_preferred:
        body = plain_text
    else:
        body = html_text
    if not body:
        raw_body = _decode_body((payload.get("body") or {}).get("data"))
        is_html = str(payload.get("mimeType") or "").lower() == "text/html"
        body = _html_to_text(raw_body) if is_html else raw_body
    internal_ms = int(message.get("internalDate") or 0)
    email_date = (
        formatdate(internal_ms / 1000, usegmt=True)
        if internal_ms
        else headers.get("date", "")
    )
    return {
        "from": headers.get("from", ""),
        "subject": headers.get("subject", "Bank transaction alert"),
        "body": body,
        "date": email_date,
        "message_id": str(message.get("id") or ""),
        "authentication_results": headers.get("authentication-results", "").lower(),
        "internal_date": str(internal_ms),
    }


def list_recent_messages(
    access_token: str,
    after_internal_ms: int | None,
    sender_domains: list[str],
) -> list[dict[str, Any]]:
    if not sender_domains:
        return []
    if after_internal_ms:
        query = f"after:{max(0, after_internal_ms // 1000 - 60)}"
    else:
        query = "newer_than:7d"
    sender_query = "{ " + " ".join(f"from:{domain}" for domain in sender_domains) + " }"
    query = f"{query} {sender_query}"
    messages: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        params: dict[str, Any] = {"q": query, "maxResults": 100}
        if page_token:
            params["pageToken"] = page_token
        page = gmail_get(access_token, "messages", params)
        for item in page.get("messages", []):
            if isinstance(item, dict) and item.get("id"):
                messages.append(item)
        page_token = page.get("nextPageToken")
        if not page_token:
            break
    return messages


def fetch_message(access_token: str, message_id: str) -> dict[str, Any]:
    return gmail_get(access_token, f"messages/{message_id}", {"format": "full"})



def revoke_refresh_token(refresh_token: str) -> None:
    response = httpx.post(
        "https://oauth2.googleapis.com/revoke",
        data={"token": refresh_token},
        headers={"content-type": "application/x-www-form-urlencoded"},
        timeout=10,
    )
    if response.status_code not in {200, 400}:
        response.raise_for_status()
