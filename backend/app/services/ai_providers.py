"""Provider-neutral AI adapters for IPÌLẸ̀.

Financial calculations remain in IPÌLẸ̀ engines. Providers receive only the
verified prompt assembled by the analyst service; they never receive a DB
session or direct access to household records.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from app.services.privacy_gateway import provider_context_allowed


class AIProviderError(RuntimeError):
    """Raised when an external AI provider cannot complete a request."""


@dataclass(frozen=True)
class AICompletion:
    text: str
    provider: str
    model: str


class AITextProvider(Protocol):
    name: str
    model: str

    def complete(self, system: str, user: str) -> AICompletion: ...


class OpenAIProvider:
    name = "openai"
    endpoint = "https://api.openai.com/v1/chat/completions"

    def __init__(self, api_key: str, model: str, timeout: float = 25.0) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout = timeout

    def complete(self, system: str, user: str) -> AICompletion:
        if not self.api_key:
            raise AIProviderError("OpenAI is not configured.")
        try:
            response = httpx.post(
                self.endpoint,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.2,
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            body = response.json()
            text = body["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise AIProviderError("OpenAI returned an empty response.")
            return AICompletion(text=text.strip(), provider=self.name, model=self.model)
        except AIProviderError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("OpenAI request failed.") from exc


class GeminiProvider:
    name = "gemini"
    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "{model}:generateContent"
    )

    def __init__(self, api_key: str, model: str, timeout: float = 25.0) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.timeout = timeout

    def complete(self, system: str, user: str) -> AICompletion:
        if not self.api_key:
            raise AIProviderError("Gemini is not configured.")
        url = self.endpoint.format(model=self.model)
        try:
            response = httpx.post(
                url,
                headers={
                    "x-goog-api-key": self.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": user}]}],
                    "generationConfig": {"temperature": 0.2},
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            body = response.json()
            parts = body["candidates"][0]["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts)
            if not text.strip():
                raise AIProviderError("Gemini returned an empty response.")
            return AICompletion(text=text.strip(), provider=self.name, model=self.model)
        except AIProviderError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIProviderError("Gemini request failed.") from exc


class AIProviderRouter:
    """Primary/fallback routing with no provider-specific logic in callers."""

    def __init__(
        self,
        primary: AITextProvider | None,
        fallback: AITextProvider | None = None,
    ) -> None:
        self.primary = primary
        self.fallback = fallback

    def complete(self, system: str, user: str) -> AICompletion | None:
        if self.primary is None:
            return None
        try:
            return self.primary.complete(system, user)
        except AIProviderError:
            if self.fallback is None:
                raise
            return self.fallback.complete(system, user)


def build_provider_router(settings) -> AIProviderRouter:
    """Construct configured providers without exposing credentials to callers."""
    timeout = float(settings.ai_provider_timeout_seconds)
    openai = (
        OpenAIProvider(settings.openai_api_key, settings.openai_model, timeout)
        if settings.openai_api_key.strip()
        else None
    )
    gemini = (
        GeminiProvider(settings.gemini_api_key, settings.gemini_model, timeout)
        if settings.gemini_api_key.strip()
        else None
    )
    providers = {"openai": openai, "gemini": gemini}
    primary_name = settings.ai_primary_provider.strip().lower()
    fallback_name = settings.ai_fallback_provider.strip().lower()
    primary = providers.get(primary_name)
    fallback = providers.get(fallback_name) if fallback_name != primary_name else None
    if primary is None:
        # If only the secondary credential is configured, use it rather than
        # silently disabling the external AI integration.
        primary = gemini if primary_name == "openai" else openai
    if fallback is primary:
        fallback = None
    return AIProviderRouter(primary=primary, fallback=fallback)


def configured_ai_model(settings):
    """Return a ModelClient-compatible adapter or None for local template mode."""
    if not provider_context_allowed(settings):
        return None
    router = build_provider_router(settings)
    if router.primary is None:
        return None

    class RoutedModel:
        def complete(self, system: str, user: str) -> str:
            result = router.complete(system, user)
            if result is None:
                raise AIProviderError("No AI provider is configured.")
            return result.text

    return RoutedModel()
