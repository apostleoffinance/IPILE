# IPÌLẸ̀ AI provider configuration

IPÌLẸ̀ keeps AI providers behind a server-side adapter. The application and
financial engines depend on a provider-neutral interface, not an OpenAI or
Gemini SDK/API shape.

## Environment

All values are optional; never put provider credentials in NEXT_PUBLIC_*
variables or frontend build configuration.

| Variable | Default | Purpose |
|---|---|---|
| OPENAI_API_KEY | empty | Server-side OpenAI credential |
| OPENAI_MODEL | gpt-4.1-mini | OpenAI model identifier |
| GEMINI_API_KEY | empty | Server-side Gemini credential |
| GEMINI_MODEL | gemini-2.5-flash | Gemini model identifier |
| AI_PRIMARY_PROVIDER | openai | First provider attempted |
| AI_FALLBACK_PROVIDER | gemini | Fallback after provider transport/API failure |
| AI_PROVIDER_TIMEOUT_SECONDS | 25 | Per-request timeout (1–120 seconds) |

Configure the keys as Render environment variables for the API service. Do not
add them to GitHub, Cloudflare frontend variables, or client-side code. Staging
and production should use separate credentials and provider projects where
available.

## Routing behaviour

1. If no provider key is configured, the existing deterministic local template model remains active.
2. If the selected primary key is absent but the other provider is configured, the configured provider is used.
3. If the primary provider returns an API/transport error, the configured fallback is attempted once.
4. If both providers fail, the API returns a retryable HTTP 503. Provider response bodies, credentials and request payloads are not returned.
5. If a provider returns a financial figure that is not in the verified engine payload, the existing response validator rejects it. That validation failure is not retried against another provider.

## Data boundary

This phase does not yet introduce the dedicated Privacy Gateway. Until Phase 2
is implemented, the existing verified analyst payload is the only input to the
provider. Do not add names, email addresses, account numbers, raw transaction
descriptions or other direct identifiers to the AI prompt.

## Verification

Run from backend/:

    pip install -e ".[dev]"
    ruff check app tests
    pytest -q tests/test_ai.py tests/test_ai_providers.py

A successful unit test run is necessary but not sufficient for production
enablement. Configure provider secrets in the target environment and perform
a controlled staging smoke test before enabling external AI for customers.