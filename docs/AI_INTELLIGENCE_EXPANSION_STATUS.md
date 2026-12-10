# IPÌLẸ̀ AI Intelligence Expansion — Status

This is a separate enhancement track extending the original Phase 11 AI analyst.
The original product roadmap and completed phase history remain unchanged.

## Product initiatives aligned to this architecture

- [Conversational Financial Assistant](./CONVERSATIONAL_FINANCIAL_ASSISTANT.md) — shared assistant foundation for conversational financial questions, voice transaction capture and conversational allocation.
- [Next Build Direction](./NEXT_BUILD_DIRECTION.md) — the five-domain IPÌLẸ̀ product strategy.

The Conversational Financial Assistant is intended to become the universal IPÌLẸ̀ assistant over time. Its first supported tools are deliberately limited to Money and Plan. Wealth and Connect access will be introduced progressively through the same privacy, context, permission and tool-governance layers.

## Sequence and gates

| Expansion phase | Scope | Status | Gate |
|---|---|---|---|
| 1 | OpenAI + Gemini provider abstraction | complete | Local Ruff + 538 backend tests passed; operator confirmed Cloudflare Workers staging and Render deployment passed |
| 2 | Privacy Gateway + Financial Context Engine | in_progress | Privacy/context tests, role-boundary review, staging validation and log review |
| 3 | Deterministic financial calculations + model tool calling | queued | Phase 2 accepted and recorded complete |

## Phase 2 implementation notes

The implementation is being delivered on `feat/privacy-gateway-financial-context-engine`.

- `app/services/privacy_gateway.py` defines the allowed assistant intents and context sections, role-derived data scopes, a fail-closed provider gate, and a final redaction pass for identifiers, credentials, email addresses, phone/account-like digit strings and UUIDs.
- `app/services/financial_context.py` assembles bounded, read-only context from existing IPÌLẸ̀ services and models. It reuses account and transaction visibility rules, filters member/viewer budgets and obligations, limits personal funds/goals to visible accounts, and attaches currency, scope, as-of date, source and actual/expected/forecast metadata.
- The provider-facing context excludes ORM objects, household/member/user IDs, account IDs, free-form transaction descriptions and credentials. The model receives only the minimised context, never a database session.
- The existing `/ai/explain` path now passes external requests through the Privacy Gateway and Financial Context Engine. Model output is validated against the exact minimised context sent to the provider.
- External provider execution now requires all three independent settings: `AI_EXTERNAL_PROVIDER_ENABLED`, `AI_PRIVACY_GATEWAY_ENABLED` and `AI_FINANCIAL_CONTEXT_ENABLED`. All remain false by default. No production provider switch should be enabled as part of this PR.
- New tests cover role/intent policy, redaction, feature-gate combinations, context provenance, and exclusion of personal accounts from viewer context.

### Phase 2 acceptance still required

- Ruff and the full backend test suite pass with the new privacy/context tests.
- Add or verify integration coverage for member-owned personal records and cross-household denial through the authenticated API dependency.
- Review the resulting staging context with synthetic data and verify provider payloads contain no identifiers or unneeded personal information.
- Inspect Render logs to confirm no raw context, prompts, credentials or sensitive payloads are emitted.
- Keep all three external-AI switches false until the above evidence is accepted.

## Phase 1 implementation notes

- Provider-neutral completion contract and normalized result metadata.
- OpenAI Chat Completions adapter and Gemini generateContent adapter using server-side HTTP calls.
- Primary/fallback routing; one fallback attempt after provider/API transport failure.
- Provider/model identifiers are configurable; API keys remain backend-only.
- No new runtime dependency: httpx is already in the backend dependency set.
- Existing deterministic template model remains the default when no external AI key is active.
- External provider calls are disabled by default with AI_EXTERNAL_PROVIDER_ENABLED=false. Do not enable this switch until Phase 2 privacy controls are deployed and verified.
- The existing verified-metrics response validator remains in place; an invented amount is rejected and is not retried against another model.
- Provider failure returns a generic retryable 503 without returning upstream response bodies or credentials.

## Phase 1 verification evidence

- Run `ruff check app tests` from backend/.
- Run `pytest -q tests/test_ai.py tests/test_ai_providers.py` from backend/.
- Run the full backend regression suite.
- Run a controlled staging smoke test with separate staging provider credentials after the privacy gate is approved.
- Inspect logs to confirm provider secrets and prompts are not logged.

Phase 1 must remain in_progress until all required verification is evidenced. Phase 2 and Phase 3 must not start before then.

## Implementation guardrails for the conversational assistant

- Do not enable external model calls with household financial context before the Privacy Gateway and Financial Context Engine are deployed and verified.
- Do not give the model direct database access or unrestricted tool execution.
- Start with allowlisted, read-only Money and Plan tools.
- Use deterministic financial services for calculations, including the existing allocation engine.
- Require explicit user confirmation for transaction writes and allocation-rule changes.
- Reuse existing transaction validation, household permissions, idempotency and audit services.
- Treat voice as an input method to the same assistant pipeline, not as a separate agent or provider architecture.
- Do not mark an expansion phase complete until its documented verification gates pass.
