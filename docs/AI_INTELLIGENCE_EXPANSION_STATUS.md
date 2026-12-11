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

The Phase 2 implementation is present on `main`; this hardening branch adds additional provider-boundary regression coverage. Code implementation and operational acceptance are tracked separately.

- `app/services/privacy_gateway.py` defines the allowed assistant intents and context sections, role-derived data scopes, a fail-closed provider gate, and a final redaction pass for identifiers, credentials, email addresses, phone/account-like digit strings and UUIDs.
- `app/services/financial_context.py` assembles bounded, read-only context from existing IPÌLẸ̀ services and models. It reuses account and transaction visibility rules, filters member/viewer budgets and obligations, limits personal funds/goals to visible accounts, and attaches currency, scope, as-of date, source and actual/expected/forecast metadata.
- The provider-facing context excludes ORM objects, household/member/user IDs, account IDs, free-form transaction descriptions and credentials. The model receives only the minimised context, never a database session.
- The existing `/ai/explain` path now passes external requests through the Privacy Gateway and Financial Context Engine. Model output is validated against the exact minimised context sent to the provider.
- External provider execution now requires all three independent settings: `AI_EXTERNAL_PROVIDER_ENABLED`, `AI_PRIVACY_GATEWAY_ENABLED` and `AI_FINANCIAL_CONTEXT_ENABLED`. All remain false by default. No production provider switch should be enabled as part of this PR.
- New tests cover role/intent policy, redaction, feature-gate combinations, context provenance, member-owned account visibility, viewer shared-only visibility, unlinked savings exclusion, and mismatched household membership rejection. The hardening branch additionally normalizes camelCase and punctuation variants of sensitive keys and excludes free-form description/memo/narration fields at the final provider boundary.

### Phase 2 acceptance still required

The code-level implementation is in place. Phase 2 remains **in progress** until the following verification evidence is recorded:

- Run Ruff and the full backend test suite on the hardening branch; record the actual results.
- Re-run the role-boundary automated tests, including member-owned account visibility, viewer shared-only visibility, unlinked savings exclusion, and mismatched household membership rejection.
- Owner and partner staging dashboard checks passed on the current staging release.
- Member and viewer live-login checks are deferred until production email authentication is available. Do not represent these manual checks as passed.
- Review synthetic provider-bound context and confirm that identifiers, credentials, free-form transaction descriptions/memos/narrations and accidental PII are excluded or redacted.
  - The reproducible diagnostic test is `cd backend && python -m pytest tests/test_privacy_gateway.py::test_provider_bound_context_can_be_manually_inspected -v -s`. It prints the synthetic sanitized payload, performs local privacy/read-only assertions, and does not call an external provider. Manually inspect retained labels and values; passing assertions do not prove that arbitrary free-text labels contain no personal information.
- Inspect Render logs for the deployed release and confirm no raw context, prompts, credentials or sensitive provider payloads are emitted. No logging of prompt/context payloads should be introduced.
- Keep all three external-AI switches false until all operational and role-isolation acceptance evidence is reviewed and explicitly accepted.

### Phase 2 deployment and operator evidence

- Staging liveness endpoint returned HTTP 200.
- Staging readiness endpoint returned HTTP 200 with database connected and migrations current.
- Staging frontend returned HTTP 200.
- Staging release SHA matched 8eecbad6472c0987bb6d8e7b7e55ca3757c8f3fb.
- Owner and partner dashboard validation passed.
- Member/viewer manual staging validation is deferred; production email authentication is a prerequisite for those user journeys.


## Phase 1 implementation notes

- Provider-neutral completion contract and normalized result metadata.
- OpenAI Chat Completions adapter and Gemini generateContent adapter using server-side HTTP calls.
- Primary/fallback routing; one fallback attempt after provider/API transport failure.
- Provider/model identifiers are configurable; API keys remain backend-only.
- No new runtime dependency: httpx is already in the backend dependency set.
- Existing deterministic template model remains the default when no external AI key is active.
- External provider calls remain disabled by default. Enabling requires all three switches and acceptance of the Phase 2 privacy gate.
- The existing verified-metrics response validator remains in place; an invented amount is rejected and is not retried against another model.
- Provider failure returns a generic retryable 503 without returning upstream response bodies or credentials.

## Phase 1 verification evidence

- Operator-reported Ruff check passed.
- Operator-reported full backend regression passed: 538 tests, 0 failures.
- Operator confirmed Cloudflare Workers staging and Render deployment passed.
- External-provider log inspection remains part of Phase 2's privacy acceptance gate.

Phase 1 is recorded complete based on the reported verification. Phase 2 is in progress; Phase 3 remains queued.

## Implementation guardrails for the conversational assistant

- Do not enable external model calls with household financial context before the Privacy Gateway and Financial Context Engine are deployed and verified.
- Do not give the model direct database access or unrestricted tool execution.
- Start with allowlisted, read-only Money and Plan tools.
- Use deterministic financial services for calculations, including the existing allocation engine.
- Require explicit user confirmation for transaction writes and allocation-rule changes.
- Reuse existing transaction validation, household permissions, idempotency and audit services.
- Treat voice as an input method to the same assistant pipeline, not as a separate agent or provider architecture.
- Do not mark an expansion phase complete until its documented verification gates pass.
