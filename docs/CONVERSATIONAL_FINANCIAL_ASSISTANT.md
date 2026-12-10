# Conversational Financial Assistant — Engineering Specification

**Initiative:** IPÌLẸ̀ Intelligence  
**Related product direction:** [NEXT_BUILD_DIRECTION.md](./NEXT_BUILD_DIRECTION.md)  
**Related AI track:** [AI_INTELLIGENCE_EXPANSION_STATUS.md](./AI_INTELLIGENCE_EXPANSION_STATUS.md)  
**Status:** Proposed implementation specification  
**Implementation branch:** `feat/conversational-financial-assistant-foundation`

---

## 1. Purpose

Deliver the customer-requested capabilities as the first user-facing initiative under IPÌLẸ̀ Intelligence:

- **Issue 11 — Voice-based transaction recording**
- **Issue 12 — Conversational financial allocation**

These capabilities must share one conversational assistant foundation. They are not separate AI products or independent provider integrations.

The assistant is intended to become the universal IPÌLẸ̀ financial assistant over time. Its first release is deliberately limited to verified **Money** and **Plan** capabilities. Wealth and Connect tools can be added later without changing the conversation contract.

## 2. Product decision

Build one assistant experience that can be accessed throughout IPÌLẸ̀. Expand its capabilities progressively:

| Initial capability | Domain | User outcome |
|---|---|---|
| Financial questions and explanations | Money / Plan | Understand verified household financial information |
| Voice transaction capture | Money | Turn spoken descriptions into editable transaction drafts |
| Conversational allocation | Plan | Preview a deterministic allocation based on user goals and household context |

The assistant should not be restricted architecturally to Money and Plan. It should be **universal in product intent, phased in actual tool access**.

## 3. Repository findings and reuse requirements

The current backend already contains important capabilities:

- `app/services/ai_providers.py`: OpenAI/Gemini provider abstraction and fallback routing.
- `app/services/ai_engine.py`: current text completion and verified-number response validation.
- `app/services/ai_analyst.py`: verified household financial context assembly.
- `app/services/allocation_engine.py`: deterministic allocation calculation.
- `app/services/allocations.py`: persisted allocation rules, recognised income and allocation runs.
- `app/api/v1/ai.py`: existing AI explanation endpoint.
- `app/api/v1/transactions.py`: transaction validation, household visibility, role checks, audit and idempotency.
- `app/api/v1/allocations.py`: allocation-rule creation and allocation-run endpoints.

**Do not create a second transaction ledger, financial calculator or allocation engine.** New assistant capabilities must call existing domain services and preserve their invariants.

The current provider abstraction is text-completion oriented. It is not yet a governed tool-calling runtime. The assistant must not be implemented by giving a model direct database access or unrestricted API credentials.

## 4. Alignment with the AI architecture and mandatory gates

The repository's AI expansion status currently identifies this sequence:

1. Provider abstraction — still marked `in_progress`, with lint, provider tests, AI regression, full backend regression and controlled staging verification outstanding.
2. Privacy Gateway + Financial Context Engine — queued.
3. Deterministic financial calculations + model tool calling — queued.

This initiative must respect that sequence. In particular:

- Do not enable external model calls for household financial data before the privacy gateway and context controls are implemented, tested and accepted.
- Do not add model-directed write access.
- Do not bypass the existing verified-metrics validation for the current analyst.
- Do not mark the provider phase complete without the evidence required by the status document.

### Target request lifecycle

```text
User input (typed text or transcript)
        |
        v
Authentication + active household context
        |
        v
Privacy Gateway
  - classify request
  - minimise context
  - apply role and data-scope permissions
  - redact or exclude unnecessary sensitive fields
        |
        v
Financial Context Engine
  - retrieve verified facts through domain services
  - attach provenance, currency and as-of metadata
        |
        v
Provider-neutral interpretation layer
  - intent classification
  - structured extraction / response
  - no direct database access
        |
        v
Schema validation + policy validation
        |
        +--------------------+
        |                    |
        v                    v
Read-only answer       Proposed action / preview
                            |
                            v
                    User review and approval
                            |
                            v
                    Existing domain service/API
                            |
                            v
                    Idempotency + audit + persistence
```

The model interprets intent and proposes structured data. Domain services remain the source of truth for calculations and writes.

## 5. Core architecture components

### 5.1 Conversation API

Introduce a dedicated assistant API namespace rather than expanding `/ai/explain` into a general-purpose endpoint.

Proposed initial contracts (final route names may be adjusted to match repository conventions):

- `POST /api/v1/assistant/turn` — accept a user message and return a typed assistant response.
- `POST /api/v1/assistant/voice/transcriptions` — optional server-side transcription adapter endpoint if browser speech recognition is not sufficiently accurate.
- `POST /api/v1/assistant/actions/{action_id}/confirm` — confirm an existing, validated action draft.
- `GET /api/v1/assistant/conversations/{conversation_id}` — retrieve conversation history if persistence is enabled.

A turn response should distinguish:
- `message`: user-facing explanation.
- `intent`: recognised task.
- `data`: typed, validated response payload.
- `pending_action`: optional action draft requiring confirmation.
- `requires_clarification`: whether a missing or ambiguous detail blocks progress.
- `sources`: domain services and as-of timestamps used to produce the answer.

Do not return provider credentials, hidden prompts, raw provider payloads or unnecessary private financial data.

Conversation persistence and retention need an explicit privacy decision. Never persist raw audio in the initial MVP. If conversation history is stored, scope every record to the authenticated user and household and define retention/deletion behaviour before enabling it.

### 5.2 Privacy Gateway

The gateway is mandatory before external model calls with personal or household financial context.

Responsibilities:
- Authenticate the caller and resolve the selected household.
- Enforce role, household, personal/shared transaction and account visibility rules.
- Classify the request and identify the minimum context needed.
- Exclude unrelated personal data and secrets.
- Apply safe prompt/context construction.
- Prevent prompt content from changing tool permissions or policy.
- Define logging rules that exclude credentials, raw sensitive payloads and unnecessary prompts.
- Provide a single auditable boundary for all future AI capabilities.

### 5.3 Financial Context Engine

Build context through existing verified services, not ad hoc model-generated SQL.

Initial Money and Plan context tools:
- Household financial summary.
- Safe-to-Spend.
- Current budgets and spending.
- Upcoming obligations.
- Savings funds and goals.
- Allocation rules and latest allocation run.
- Visible accounts and categories for transaction draft resolution.

Every financial fact should retain:
- Currency.
- Scope (household/shared or member/personal).
- As-of date/time.
- Source service.
- Whether the value is actual, expected, forecast or user-provided.

Do not combine currencies unless an existing, explicit conversion service provides a verified base-currency amount and conversion metadata.

### 5.4 Provider-neutral structured interpretation

Extend the existing provider abstraction with a structured-output contract only after privacy controls are in place.

Requirements:
- Provider-neutral typed request/response interface.
- Strict JSON/schema validation.
- Explicit intent allowlist.
- Bounded output size and timeouts.
- Safe handling of malformed, refused or incomplete output.
- No provider-specific logic in domain services.
- No model-directed execution of arbitrary functions.

A model response is untrusted input. Validate every field, identifier, enum, amount, date and reference before using it.

### 5.5 Governed domain tools

The assistant should call an allowlisted set of application services through a server-side tool registry.

Initial tools are read-only:
- `get_household_financial_summary`
- `get_safe_to_spend`
- `get_budgets`
- `get_upcoming_obligations`
- `get_savings_funds_and_goals`
- `get_allocation_rules`
- `preview_allocation`
- `get_visible_accounts`
- `get_valid_transaction_categories`

The model may request a tool by a known name and validated arguments. The server decides whether the authenticated user is permitted to call it. Never let the model choose arbitrary URLs, SQL, Python, shell commands or unrestricted service methods.

## 6. Issue 11 — Voice-based transaction recording

### User experience

Example:

> "I spent ₦15,000 on groceries today using my GTBank account."

Expected flow:

1. User activates the microphone.
2. Speech is converted to text.
3. The transcript is displayed and can be corrected.
4. The assistant extracts a structured transaction draft.
5. The backend resolves category/account only when the match is unambiguous and visible to the caller.
6. Missing or ambiguous required fields trigger a clarification question.
7. The user reviews and edits the draft.
8. The user explicitly confirms.
9. The frontend submits through the existing transaction API with an idempotency key.
10. The existing transaction service performs validation, audit and persistence.

### Structured draft

The draft should represent only fields supported by the existing transaction contract, for example:

- `type`
- `amount`
- `currency`
- `date`
- `account_id`
- `category_id`
- `merchant`
- `description`
- `access_scope`
- `member_id` where permitted

The model should initially return human-readable account/category candidates or stable identifiers from a server-provided allowlist. It must never invent UUIDs.

### Safety requirements

- No automatic ledger write from speech or model output.
- Confirmation is mandatory for every transaction.
- Amount, currency, transaction type and account must be explicit or clarified.
- Do not guess an account from a bank name where multiple accounts match.
- Enforce household role and personal/shared visibility using existing transaction rules.
- Reuse the existing `Idempotency-Key` transaction creation contract.
- Retain the same idempotency key for retries of the same confirmed logical action.
- Do not let a retry create a duplicate transaction.
- Do not default a transfer, investment or other paired transaction into a simple expense.
- Keep raw audio out of backend persistence for the MVP.

### Speech recognition approach

Start with an interchangeable speech-to-text interface. Evaluate browser speech recognition against a server-side transcription provider using consented test samples, including Nigerian English accents, common Nigerian currency expressions and code-switching. Do not commit to a paid provider until accuracy, latency, privacy and cost are measured.

The first release can use speech-to-text followed by the same text interpretation pipeline used by typed messages.

## 7. Issue 12 — Conversational financial allocation

### User experience

Example:

> "Help me allocate my monthly income across household expenses, rent, emergency savings and my child's education."

Expected flow:

1. Assistant identifies whether the user wants a hypothetical plan or a plan based on actual household data.
2. It retrieves the minimum verified Money and Plan context.
3. It asks for missing details rather than assuming income, obligations, currency or priorities.
4. It converts the user's goals into a proposed allocation draft.
5. The existing deterministic allocation engine calculates the preview.
6. The assistant explains funded amounts, surplus and unfunded mandatory items.
7. The user can adjust the proposal and request a recalculation.
8. The user explicitly approves before any persistent allocation rules are created or changed.
9. A dedicated backend confirmation operation validates and persists the approved rules atomically and writes an audit record.

### Calculation rules

- Reuse `allocation_engine.allocate` and the domain services in `allocations.py`.
- Do not ask the LLM to calculate final allocation amounts.
- Clearly distinguish user-provided hypothetical income from recognised household income.
- Show currency and calculation period.
- Preserve rule ordering, priority, mandatory flags, destination types and current validation rules.
- Do not silently overwrite existing allocation rules.
- A preview must not mutate allocation rules, allocation runs, balances or ledger entries.
- If the proposal is based on actual income, use the existing recognised-income calculation and disclose the relevant period.
- If destinations cannot be resolved to valid household records, ask the user to select them.

### Persistence design

The current API exposes rule creation and allocation-run operations separately. Before the assistant can save a multi-rule proposal safely, implement a backend confirmation service that:
- Revalidates all proposed rules.
- Checks caller role and household ownership of every destination.
- Persists the approved rule set in one database transaction.
- Produces or refreshes the relevant allocation run.
- Writes an audit record.
- Supports an idempotency key so duplicate confirmation requests cannot duplicate rules or runs.

Do not create a new allocation model or calculation engine for conversational allocation.

## 8. Permissions and action policy

| User role | Ask questions | Preview transaction | Confirm transaction | Preview allocation | Save allocation rules |
|---|---:|---:|---:|---:|---:|
| Owner | Yes | Yes | Yes | Yes | Yes |
| Partner | Yes | Yes | Yes | Yes | Yes |
| Member | Yes, within permitted context | Yes, within existing transaction scope | Only within existing transaction permissions | As permitted by household policy | No, unless explicitly granted by existing role policy |
| Viewer | Yes, read-only | No write draft | No | Read-only or preview only | No |
| Advisor | Yes, read-only | No | No | Read-only or preview only | No |

This matrix is a target policy. Implementation must follow actual existing access-control rules and tests; do not broaden permissions as part of the assistant feature.

## 9. Frontend experience

Provide one assistant entry point available throughout the authenticated application.

The assistant supports:
- Typed messages.
- Microphone input where supported.
- Transcript correction before interpretation.
- Financial answer cards with source/as-of context.
- Transaction draft review and edit.
- Allocation preview and adjustment.
- Clear confirmation actions for any persistent change.
- Loading, clarification, provider-unavailable and validation-error states.

Voice and text must use the same backend interpretation and policy pipeline. Do not create a separate voice-only agent.

## 10. Delivery sequence and acceptance gates

### Step 0 — Verify the existing AI provider phase

- Run provider adapter tests.
- Run existing AI tests.
- Run backend lint and full regression suite.
- Verify logs do not expose prompts, secrets or sensitive financial payloads.
- Keep external provider calls disabled until the next gate is accepted.

**Exit:** Phase 1 status is updated only with evidence that every existing gate has passed.

### Step 1 — Privacy Gateway and Financial Context Engine

- Implement household/user/role-aware context assembly.
- Define minimal context contracts and provenance metadata.
- Add privacy-safe logging and redaction.
- Add tests for cross-household access, personal/shared data boundaries and read-only roles.
- Keep external calls disabled until these controls are verified.

**Exit:** Privacy and context tests pass; controlled staging validation is approved.

### Step 2 — Structured assistant runtime

- Add provider-neutral structured output.
- Add typed intent and response schemas.
- Add allowlisted read-only tool registry.
- Add schema and policy validation.
- Add deterministic fallback behaviour when providers are disabled or unavailable.

**Exit:** Assistant can answer supported Money/Plan questions using verified domain data and cannot execute writes.

### Step 3 — Conversational allocation preview

- Implement allocation intent extraction.
- Build preview service using existing allocation engine.
- Return explanation plus deterministic allocation lines.
- Add adjustment and clarification loop.
- Test currency, period, mandatory rules, surplus and unfunded mandatory items.

**Exit:** Users can preview and adjust allocations without mutating financial records.

### Step 4 — Approved allocation persistence

- Implement atomic multi-rule confirmation.
- Add role, destination and household validation.
- Add idempotency and audit records.
- Test duplicate confirmations and rollback behaviour.

**Exit:** Approved allocation proposals can be safely persisted.

### Step 5 — Voice transaction capture

- Add microphone/transcription interface.
- Add typed transaction extraction schema.
- Add visible account/category resolution.
- Add clarification and review UI.
- Confirm through existing transaction API with idempotency.
- Test ambiguous accounts, currencies, accents/transcripts, permissions and duplicate retries.

**Exit:** User can record a transaction by voice, review it and explicitly confirm one safe ledger write.

### Step 6 — Expand assistant capabilities

After the Money/Plan experience is reliable:
- Add Wealth read-only portfolio context.
- Add Connect provider status and supported account context.
- Add specialised agents behind the same permission and tool registry.
- Introduce any additional autonomous actions only through explicit mandates, policy checks and auditability.

## 11. Non-negotiable invariants

1. The model never has direct database access.
2. The model never decides its own permissions.
3. The model never supplies the source of truth for financial calculations.
4. No transaction is written without explicit user confirmation.
5. No allocation rule is persisted from an unapproved proposal.
6. All financial writes use existing domain services and validations.
7. All writes are household-scoped, authorised, idempotent and auditable.
8. Personal data is minimised before any external provider call.
9. Provider failure must not silently fabricate a financial answer.
10. Every displayed financial figure has a verified source, currency and relevant as-of period.

## 12. First implementation slice

The first code slice should be **Step 1: Privacy Gateway + Financial Context Engine**, after completing the verification gate for the existing provider abstraction.

Do not begin by adding a microphone button or a generic chat component. Those are user-interface entry points; the reusable and safety-critical foundation is the governed context and assistant runtime.

The first end-to-end feature after that foundation should be **conversational allocation preview**, because the repository already has a deterministic allocation engine to reuse. Voice transaction capture follows using the existing transaction endpoint and idempotency contract.
