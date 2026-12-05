# IPÌLẸ̀ Intelligence — AI Implementation Architecture & Delivery Playbook

**Document type:** Product and engineering architecture  
**Status:** Living implementation specification  
**Scope:** AI-powered personal financial intelligence using OpenAI and Google Gemini  
**Deployment policy:** **STAGING ONLY — production changes and deployments are prohibited until explicit release approval.**

---

## 1. Purpose and architectural decision

IPÌLẸ̀ is being developed as an AI-powered personal financial intelligence and decision-support platform.

The foundational decision is:

> **IPÌLẸ̀ owns the financial intelligence, customer context, calculations, permissions, data and decision-support workflows. OpenAI and Gemini provide language reasoning, interpretation and conversational interaction.**

IPÌLẸ̀ must not become a thin wrapper around ChatGPT or Gemini. Its defensible value is its financial data model, deterministic calculation services, customer context, privacy controls, orchestration, decision-support workflows and partner integrations.

OpenAI and Gemini are interchangeable providers behind a provider-neutral interface. The customer interacts with IPÌLẸ̀ and does not need to know which provider handled a request.

### Product positioning

**IPÌLẸ̀ Intelligence = Proprietary Financial Intelligence Engine + Multi-Model AI Layer.**

IPÌLẸ̀ remains a financial aggregator and orchestration platform, not a custodian of customer funds. Regulated partners remain responsible for custody, account administration and investment execution.

---

## 2. Product experience and intended capabilities

The experience should feel like a personal financial intelligence assistant, not a generic chatbot.

### Core capability areas

1. **Financial health:** explain income, expenses, savings capacity, liabilities, liquidity and trends.
2. **Cash-flow intelligence:** analyse inflows/outflows, recurring expenses, spending patterns and cash-flow pressure.
3. **Affordability:** simulate purchases and commitments against verified financial data and customer goals.
4. **Savings intelligence:** track savings behaviour, capacity, goals and progress.
5. **Financial forecasting:** model cash-flow scenarios and goal trajectories using explicit assumptions.
6. **Investment intelligence:** explain portfolio composition, performance, risk and scenarios; respect suitability and regulatory boundaries.
7. **Risk and behaviour analysis:** identify unusual patterns, concentration, liquidity risks and behavioural trends.
8. **Decision support:** explain trade-offs, assumptions, risks and possible next steps.
9. **Proactive insights:** notify users about meaningful changes only when supported by verified data and user permissions.

### Initial customer questions

- How healthy are my finances?
- Where is my money going?
- Can I afford this?
- Am I on track to achieve my goals?
- What should I pay attention to next?

The initial release should prioritise conversational insights, affordability and cash-flow understanding before more advanced forecasting, portfolio intelligence and proactive alerts.

---

## 3. High-level architecture

```text
IPÌLẸ̀ Web / Mobile Experience
            |
            v
IPÌLẸ̀ Intelligence API
            |
            v
INTELLIGENCE ORCHESTRATOR
  - intent detection
  - conversation state
  - context assembly
  - policy and permission checks
  - tool selection
  - provider selection / fallback
  - response validation
            |
      +-----+------+
      |            |
      v            v
  OpenAI API    Gemini API
  Provider      Provider
      |            |
      +------+-----+
             |
             v
      PRIVACY GATEWAY
             |
             v
  FINANCIAL CONTEXT ENGINE
  - authorised customer context
  - aggregation and minimisation
  - data freshness and provenance
  - customer and tenant isolation
             |
             v
  FINANCIAL TOOL / CALCULATION LAYER
  - cash flow
  - affordability
  - savings
  - investments
  - forecasting
  - risk and behaviour
             |
             v
       IPÌLẸ̀ DATA LAYER
  PostgreSQL / Neon
  transactions / accounts / goals
  savings / investments / partner data
```

The diagram is conceptual. The Privacy Gateway and Financial Context Engine must be enforced server-side; they must not be implemented as frontend conventions.

### Responsibility boundaries

| Component | Owns |
|---|---|
| IPÌLẸ̀ frontend | Customer experience, authentication flow and presentation |
| Intelligence API | Authenticated entry point, request validation and response contract |
| Orchestrator | Intent, context, tool routing, provider choice and response assembly |
| Privacy Gateway | Consent, minimisation, redaction, data policy and provider boundary |
| Financial Context Engine | Authorised, verified and appropriately aggregated financial context |
| Financial calculation services | Deterministic financial calculations and simulations |
| Provider adapters | OpenAI/Gemini API communication and response normalisation |
| PostgreSQL / Neon | Durable financial, product and audit data |
| Regulated partners | Custody, account administration and investment execution, as applicable |

---

## 4. Multi-model provider strategy

Do not send every customer message to both providers. That duplicates cost and processing and increases unnecessary data exposure.

Start with one primary provider and one fallback provider. Benchmark both using a controlled evaluation set before introducing task-specific routing.

### Routing principles

| Request type | Strategy |
|---|---|
| Everyday financial conversations | Either configured provider |
| Complex financial reasoning | Provider selected by evaluation results |
| Financial report explanations | Either provider |
| Explanations of transaction categories | Cost-efficient model, grounded in IPÌLẸ̀ data |
| Financial planning conversations | Strong model plus deterministic financial tools |
| Provider outage or timeout | Controlled fallback to the other configured provider |
| Financial calculations | IPÌLẸ̀ deterministic calculation services only |
| Transaction execution | Authorised IPÌLẸ̀/partner workflow, never direct LLM action |

Fallback must not bypass privacy checks, policy checks, response validation or tool permissions. Do not retry a rejected or invalid financial answer with another model in a way that hides the validation failure.

### API credentials and billing

- Use the OpenAI API and Gemini API, not consumer ChatGPT/Gemini subscriptions.
- API usage is billed separately from consumer subscriptions.
- Keep API keys on the backend only.
- Never expose provider keys through frontend code, browser bundles, `NEXT_PUBLIC_*` variables or client-visible configuration.
- Use separate credentials and limits for staging and production.
- Do not put secrets in Git, PR descriptions, logs or this document.

---

## 5. Provider abstraction

Application services must not depend directly on provider-specific SDK response formats. They should call a common provider contract and receive a normalised result.

### Target interface

```python
from typing import Protocol, Any

class AIProvider(Protocol):
    async def generate_response(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_schema: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> "AICompletion":
        ...
```

### Normalised completion

A provider-neutral completion should capture, as supported:

- response text or structured content
- tool calls, if any
- provider identifier
- model identifier
- finish/stop reason
- usage metadata and token counts
- request/correlation identifier
- safe error category

Never return raw provider errors, credentials, hidden prompts or sensitive payloads to the customer.

### Provider implementations

```text
backend/
  app/
    intelligence/
      orchestrator.py
      router.py
      context_builder.py
      prompt_manager.py
      providers/
        base.py
        openai_provider.py
        gemini_provider.py
      tools/
        cashflow.py
        affordability.py
        savings.py
        investments.py
        forecasting.py
      evaluations/
        financial_accuracy.py
        response_quality.py
```

This is the target logical organisation. Reuse and extend existing repository modules where practical; do not create duplicate engines or move files simply to match this illustrative tree.

### Provider configuration

Keep provider configuration server-side and environment-specific. At minimum:

- provider enable/disable flag
- primary provider
- optional fallback provider
- provider model identifiers
- API credentials
- request timeout
- retry and rate-limit policy
- safe logging/telemetry settings

External provider calls must remain disabled until the privacy controls in Phase 2 have passed their gate.

---

## 6. Privacy Gateway

The Privacy Gateway is a mandatory boundary between IPÌLẸ̀ financial information and external AI providers.

### Data flow

```text
Authenticated customer request
          |
          v
Check customer identity and permissions
          |
          v
Check consent and purpose
          |
          v
Fetch only authorised records
          |
          v
Minimise / aggregate / redact context
          |
          v
Check outbound data policy
          |
          v
OpenAI or Gemini
```

### Privacy requirements

- Do not send unnecessary names, email addresses, account identifiers or direct identifiers to AI providers.
- Only retrieve information needed for the current purpose.
- Apply explicit consent and permission checks before accessing financial context.
- Enforce customer-level and tenant-level data isolation.
- Encrypt data in transit and at rest.
- Restrict provider payload fields through allowlists, not just ad hoc redaction.
- Keep provider payloads free of secrets and internal identifiers.
- Configure retention and deletion policies.
- Maintain audit records for AI requests, context access and tool execution.
- Review provider data processing, retention, residency and training terms.
- Do not use customer financial data for model training without an appropriate legal basis and explicit agreement.
- Do not log raw financial context or complete prompts by default.
- Apply rate limits, abuse controls and cost limits.

**Important:** Removing names and email addresses does not necessarily anonymise financial data. A combination of financial metrics can still identify a person. Treat provider-bound metrics as protected personal financial information where they can be linked to a customer.

---

## 7. Financial Context Engine

The Financial Context Engine converts authorised IPÌLẸ̀ records into a verified, purpose-specific financial context.

It is a core IPÌLẸ̀ capability, not a feature delegated to the LLM.

### Context-building responsibilities

1. Resolve the authenticated customer and tenant scope.
2. Verify access permissions and consent for the requested purpose.
3. Determine the minimum data required for the user's intent.
4. Retrieve only authorised records.
5. Normalise currency, dates, categories and account semantics.
6. Apply aggregation and minimisation.
7. Record source, freshness and calculation provenance.
8. Distinguish observed facts from estimates, projections and assumptions.
9. Produce a typed context object for the relevant financial tools.
10. Produce a minimised provider-safe explanation context only after policy checks.

### Example: affordability request

Customer asks:

> “Can I afford to buy a ₦2.5 million car?”

The system must not simply forward the question and full account history to an LLM.

Instead:

1. Detect `purchase_affordability` intent.
2. Check permission to use the relevant financial records.
3. Retrieve relevant income, expenses, debt, savings, liquidity and goal data.
4. Calculate the financial position through deterministic services.
5. Simulate the purchase and related costs using explicit assumptions.
6. Evaluate emergency reserves, income stability and goal impact.
7. Pass only the minimum verified result and assumptions to the selected model.
8. Explain the outcome, trade-offs, uncertainty and alternatives.
9. Validate the answer against the tool outputs before returning it.

Illustrative context only:

```json
{
  "intent": "purchase_affordability",
  "currency": "NGN",
  "purchase_price": 2500000,
  "financial_context": {
    "monthly_income": 1200000,
    "monthly_expenses": 650000,
    "monthly_debt_obligations": 100000,
    "liquid_savings": 3000000,
    "monthly_savings_capacity": 450000
  },
  "calculated_metrics": {
    "monthly_surplus": 450000,
    "post_purchase_liquid_savings": 500000
  }
}
```

The values above are fictional examples, not recommended thresholds or actual customer data. A real affordability assessment must account for purchase-related costs, emergency reserves, income stability, existing obligations and the customer's goals.

### Context provenance

Every financial metric used for a consequential explanation should carry internal provenance, such as:

- source record/service
- calculation version
- as-of timestamp
- currency and unit
- whether observed, calculated, estimated or forecast
- assumptions and limitations

Do not let the LLM invent missing values or silently treat estimates as facts.

---

## 8. Deterministic financial tools and calculation layer

Critical numbers must be calculated by IPÌLẸ̀ code, not generated by a language model.

### Initial tool modules

| Tool | Responsibility |
|---|---|
| `cashflow` | Income, expenses, net cash flow, trends and recurring commitments |
| `affordability` | Purchase/commitment scenarios and impact on liquidity and goals |
| `savings` | Savings capacity, goal progress and contribution scenarios |
| `investments` | Portfolio allocation, performance and risk metrics |
| `forecasting` | Cash-flow and goal projections with explicit assumptions |
| `risk` | Liquidity, concentration, volatility and exposure measures |
| `behaviour` | Spending patterns and unusual changes based on observed data |

### Tool execution rules

- The model may request an available tool; it must not execute arbitrary code or unrestricted SQL.
- The backend validates the tool name and typed arguments.
- Each tool independently checks customer scope and permissions.
- Use parameterised database queries and allowlisted operations.
- Validate currency, units, date ranges and numeric bounds.
- Apply idempotency to any state-changing operation.
- Read-only analysis tools should be separated from action/execution tools.
- Financial tool outputs must be structured and typed.
- Record tool name, version, input scope, result status and correlation ID in audit telemetry.
- Validate model explanations against tool results.
- Do not allow a model to create or modify transactions, savings instructions or investments without a separately authorised workflow and explicit user confirmation.

### LLM responsibilities

The LLM may:

- interpret a question
- explain verified metrics
- summarise trends
- compare tool-generated scenarios
- ask for missing information
- describe assumptions and limitations
- help the customer understand choices

The LLM must not:

- calculate authoritative balances or affordability
- invent missing financial information
- override deterministic risk or policy rules
- infer consent or permissions
- independently determine suitability
- execute financial transactions
- claim an action has happened when the backend has not confirmed it

---

## 9. Investment and regulated activity boundaries

Start investment intelligence with education, portfolio explanation, performance/risk analysis and scenario modelling.

Personalised investment recommendations, suitability decisions and execution require appropriate regulatory, suitability, disclosure and regulated-partner controls.

IPÌLẸ̀ does not become a custodian by adding AI. Regulated partners continue to handle custody and investment execution. The AI layer must not bypass those partner controls.

---

## 10. Conversational experience

The customer interacts with IPÌLẸ̀ Intelligence, not with a named AI provider.

A typical response may show:

- the financial period analysed
- verified metrics
- key observations
- assumptions and data freshness
- risks or limitations
- suggested next questions or actions

Illustrative interface content:

```text
IPÌLẸ̀ Intelligence

Your personal financial intelligence assistant

Monthly income:          ₦1.2m
Monthly expenses:        ₦650k
Savings capacity:        ₦450k
Savings rate:            37.5%

Observations:
- Current monthly surplus is positive.
- Expenses represent approximately 54% of income.
- Current savings capacity can be compared with your stated goals.

Explore:
- Can I afford a major purchase?
- How can I increase my savings?
- Am I ready to start investing?
```

All values in this example are fictional. A production response must show the period, source and freshness of its data and must not present stale or incomplete information as current.

---

## 11. Existing IPÌLẸ̀ technology stack

Retain the existing stack unless a measured requirement justifies a change.

| Layer | Existing technology |
|---|---|
| Frontend | Next.js 15, React 19, TypeScript |
| Backend | FastAPI, Python |
| Database | PostgreSQL on Neon |
| AI provider 1 | OpenAI API |
| AI provider 2 | Gemini API |
| Orchestration | IPÌLẸ̀-owned Python services |
| Financial calculations | Python; use NumPy/Pandas where appropriate |
| Authentication | Existing IPÌLẸ̀ authentication and authorisation |
| Frontend deployment | Cloudflare Workers Builds |
| Backend deployment | Render |
| Database hosting | Neon |
| Source control | GitHub |
| Observability | Structured logs, model usage and evaluation metrics |

Avoid introducing LangChain, a vector database, Kafka or a complex multi-agent framework without a specific demonstrated need. IPÌLẸ̀ financial information is primarily structured data; SQL and deterministic services are the appropriate starting point.

### Deployment responsibility

- **GitHub:** source control, branches, commits and pull requests.
- **Cloudflare Workers Builds:** frontend and Cloudflare Worker build/preview/deployment.
- **Render:** FastAPI backend and backend worker services.
- **Neon:** PostgreSQL staging and production databases.
- **No GitHub Actions:** GitHub Actions is not the deployment or validation platform for this project.

Backend Python tests must run in an appropriate isolated Python test environment. Cloudflare's frontend/Worker build does not by itself prove backend correctness. Staging smoke tests must cover the deployed integrated system.

---

## 12. Strict staging-only delivery policy

**All AI expansion work is staging-only until the owner explicitly authorises a production release.**

This policy applies to code, environment variables, provider credentials, databases, migrations, Cloudflare Workers, Render services, tests, telemetry and partner integrations.

### Environment targets

| Component | Target during implementation |
|---|---|
| Frontend | Cloudflare staging |
| Statement jobs Worker | Dedicated Cloudflare staging Worker only |
| Backend API | Render staging |
| Backend workers | Render staging |
| Database | Neon staging branch |
| OpenAI credentials | Staging-only credentials, when enabled after privacy gate |
| Gemini credentials | Staging-only credentials, when enabled after privacy gate |
| AI external calls | Disabled until Phase 2 privacy gate passes |
| Production | No changes or deployments |

Known staging resources from the existing project context:

- Cloudflare frontend staging Worker: `ipile-web-staging`
- Neon staging branch: `br-bitter-term-bex566zc`
- A dedicated statement-jobs staging Worker must be confirmed/configured; do not assume the production Worker is safe to use for staging.

### Non-negotiable deployment rules

1. Do not deploy AI expansion changes from `main` to production.
2. Do not change production Cloudflare Worker configuration or secrets.
3. Do not change production Render services or environment variables.
4. Do not run migrations against the production Neon branch.
5. Do not point staging services at production databases or production financial data.
6. Do not enable external AI provider calls before Phase 2 has passed.
7. Use staging-only credentials, test accounts and synthetic or appropriately controlled test data.
8. Keep staging and production secrets, databases, service bindings and URLs separate.
9. Do not merge or release the AI expansion until the relevant phase gates and explicit release approval are satisfied.
10. Any proposed production action requires a separate explicit approval.

### Staging deployment flow

```text
Feature branch / pull request
          |
          v
Cloudflare Workers Builds preview
          |
          v
Render staging build/deploy
          |
          v
Neon staging database
          |
          v
Integrated staging smoke tests
          |
          v
Phase acceptance gate
          |
          v
Next phase (only after acceptance)
```

For Cloudflare Worker projects, configure the staging Worker with the repository, staging branch, correct root directory, build command, preview command and staging-only bindings/secrets. Do not configure the production branch to deploy this work during the implementation stage.

---

## 13. Phased implementation roadmap and acceptance gates

Work sequentially. **Complete and formally accept one phase before starting the next.** Do not silently skip gates or mark a phase complete because code has merely been committed.

### Phase 1 — AI provider abstraction: OpenAI + Gemini

**Goal:** Introduce a provider-neutral interface, normalised response contract, primary/fallback routing and safe configuration.

Deliverables:

- Common provider protocol/interface.
- OpenAI adapter.
- Gemini adapter.
- Normalised completion/result type.
- Primary/fallback router.
- Provider timeout and error handling.
- Server-side configuration.
- Provider routing and adapter tests.
- Documentation for staging configuration.
- Existing deterministic/template model remains available as the safe default.

Acceptance checklist:

- [ ] OpenAI adapter tests pass with mocked HTTP responses.
- [ ] Gemini adapter tests pass with mocked HTTP responses.
- [ ] Provider selection works for each configured provider.
- [ ] Fallback works for eligible provider failures.
- [ ] No fallback occurs for policy/financial validation failures.
- [ ] Missing credentials fail safely.
- [ ] Timeouts and malformed provider responses are handled safely.
- [ ] Provider secrets and raw error payloads are not exposed.
- [ ] External provider calls remain disabled by default.
- [ ] Existing AI endpoint and regression tests pass.
- [ ] Backend lint/type checks pass.
- [ ] Staging integration smoke test passes.
- [ ] Documentation and implementation status are updated with evidence.

**Phase 1 exit gate:** all applicable checks pass in staging and the phase is explicitly marked accepted. Phase 2 must not begin before this.

### Phase 2 — Privacy Gateway and Financial Context Engine

**Goal:** Build the enforced data boundary and verified context assembly before sending customer financial context to external AI providers.

Deliverables:

- Consent and purpose checks.
- Customer/tenant isolation.
- Field allowlists and data minimisation.
- Identifier redaction where appropriate.
- Financial context builder.
- Source, freshness and provenance metadata.
- Provider-bound payload policy validation.
- Safe audit logging.
- Privacy and isolation tests.
- Staging-only provider enablement after the gate.

Acceptance checklist:

- [ ] Cross-customer data access tests fail safely.
- [ ] Consent and purpose checks are enforced.
- [ ] Only allowlisted fields reach provider adapters.
- [ ] Direct identifiers are excluded unless specifically justified and authorised.
- [ ] Sensitive payloads are not written to ordinary application logs.
- [ ] Data freshness and provenance are available.
- [ ] Missing or stale data is represented explicitly.
- [ ] Retention and deletion controls are documented and tested where applicable.
- [ ] Provider data-processing settings and terms are reviewed.
- [ ] Privacy tests and backend regression suite pass.
- [ ] Staging smoke tests confirm the complete privacy boundary.
- [ ] External provider calls are enabled only in staging after approval.

**Phase 2 exit gate:** privacy, data-isolation and context-provenance checks pass. Phase 3 must not begin before this.

### Phase 3 — Financial calculation and tool-calling layer

**Goal:** Give the orchestrator access to safe, deterministic financial services.

Deliverables:

- Typed tool schemas and registry.
- Cash-flow tools.
- Affordability tools.
- Savings tools.
- Investment analytics tools.
- Forecasting tools.
- Risk/behaviour tools as supported by reliable data.
- Tool permission and customer-scope enforcement.
- Tool result provenance and versioning.
- Tool-call validation and response grounding.

Acceptance checklist:

- [ ] Every tool validates typed inputs and bounds.
- [ ] Every tool enforces customer/tenant scope and permissions.
- [ ] Financial calculations are deterministic and independently tested.
- [ ] Currency, date and unit handling is tested.
- [ ] Tool outputs include provenance and assumptions.
- [ ] Arbitrary SQL/code execution is not exposed to models.
- [ ] Read-only analysis is separated from state-changing actions.
- [ ] No financial transaction can be executed solely by an LLM.
- [ ] Model explanations are checked against tool results.
- [ ] Tool failure and incomplete data are handled safely.
- [ ] Full staging integration and regression tests pass.

**Phase 3 exit gate:** financial tools are accurate, permissioned, deterministic and validated end-to-end in staging.

### Phase 4 — Conversational financial intelligence interface

Deliverables:

- Customer-facing IPÌLẸ̀ Intelligence experience.
- Conversation and session handling.
- Streaming or non-streaming response experience as appropriate.
- Context-aware follow-up questions.
- Financial insight presentation with periods, sources and caveats.
- Clear handling of unavailable or stale data.
- Accessibility, responsive design and error states.

Acceptance checklist:

- [ ] The interface calls IPÌLẸ̀ APIs, never provider APIs directly.
- [ ] No provider key is exposed in browser code.
- [ ] Conversation access is customer-isolated.
- [ ] Financial figures displayed match verified backend results.
- [ ] Loading, timeout, retry and failure states are clear.
- [ ] The customer can understand the data period and assumptions.
- [ ] Staging usability and security checks pass.

### Phase 5 — Forecasting, goals and investment intelligence

Deliverables:

- Cash-flow forecasting.
- Savings and goal projections.
- Scenario modelling.
- Portfolio performance and risk explanations.
- Suitability and regulatory boundary review.
- Partner integration controls where required.

Acceptance checklist:

- [ ] Forecasts are produced by deterministic models/services.
- [ ] Forecast assumptions and uncertainty are explicit.
- [ ] Investment analytics use verified portfolio data.
- [ ] Educational information is distinguished from personalised recommendations.
- [ ] Regulated partner responsibilities are preserved.
- [ ] No unsupported execution capability is exposed.
- [ ] Staging scenario and regression tests pass.

### Phase 6 — Evaluation, proactive insights and optimisation

Deliverables:

- Golden evaluation dataset.
- Financial accuracy evaluations.
- Response quality evaluations.
- Provider comparison and cost/latency dashboards.
- Prompt and model versioning.
- Proactive insight rules and notification permissions.
- Rate limits, abuse controls and budget alerts.
- Operational runbooks.

Acceptance checklist:

- [ ] No unsupported financial figures in evaluated responses.
- [ ] Tool-grounding and citation/provenance checks pass.
- [ ] Provider quality and cost are measured on representative tasks.
- [ ] Fallback behaviour is observable and tested.
- [ ] Proactive notifications are permissioned and useful.
- [ ] Monitoring avoids unnecessary sensitive data collection.
- [ ] Staging operational readiness is signed off.

---

## 14. Testing and quality strategy

Testing must cover more than whether a model returns text.

### Unit tests

- Provider request/response normalisation.
- Primary/fallback routing.
- Timeout and error handling.
- Privacy field allowlists.
- Context assembly and provenance.
- Financial calculations.
- Tool argument validation.
- Customer isolation and permissions.
- Response grounding and unsupported-figure rejection.

### Integration tests

- Authenticated request through the AI API.
- Context retrieval from Neon staging.
- Privacy Gateway enforcement.
- Tool execution and result validation.
- Provider call using staging credentials only after Phase 2 acceptance.
- Provider failure and fallback.
- Full response returned to the staging frontend.

### Regression tests

Preserve all existing IPÌLẸ̀ functionality. AI expansion must not break existing authentication, financial aggregation, savings/investment journeys, statement processing or partner workflows.

### Evaluation dataset

Create representative synthetic test cases covering:

- ordinary financial questions
- incomplete or stale financial data
- inconsistent transactions
- multiple currencies
- affordability edge cases
- debt and liquidity constraints
- conflicting customer goals
- prompt injection attempts
- attempts to access another customer's information
- requests to execute unauthorised transactions
- provider outages and malformed responses

Use synthetic or appropriately controlled test data. Never place real customer financial information in a public test fixture.

---

## 15. Observability, cost and operational controls

Track, at minimum:

- request/correlation ID
- selected provider and model
- latency and timeout rate
- token usage and estimated API cost
- fallback rate
- tool name and execution status
- validation/rejection rate
- safe error category
- phase and deployment environment

Do not log API keys, raw provider credentials, full customer financial context or sensitive prompts by default.

Set staging usage limits and cost alerts. Make it possible to disable external providers quickly without disabling the existing safe local/template response path.

---

## 16. Existing implementation status — update this section as work progresses

This section records the known implementation state at the time this document was created. Update it whenever code, tests or deployment evidence changes.

### Existing AI functionality discovered in the repository

- `POST /api/v1/ai/explain` already exists.
- Existing services include `backend/app/services/ai_engine.py` and `ai_analyst.py`.
- A local template explanation model exists.
- The existing AI path assembles verified financial metrics.
- A test rejects invented financial amounts.
- Owner/partner access restrictions exist.
- The original roadmap's AI Phase 11 and Phase 15 were already recorded as complete.
- The AI Intelligence Expansion is a separate track; do not rewrite or falsify the original roadmap.

### Phase 1 work recorded as implemented but not yet fully verified

Feature branch: `feat/ai-intelligence-phase-1-providers`  
Pull request: [PR #132 — OpenAI and Gemini provider abstraction](https://github.com/apostleoffinance/IPILE/pull/132)

Files/components recorded as added or changed:

- `backend/app/services/ai_providers.py`
- `backend/app/core/config.py`
- `backend/app/services/ai_engine.py`
- `backend/app/api/v1/ai.py`
- `.env.example`
- `backend/tests/test_ai_providers.py`
- `docs/AI_PROVIDER_CONFIGURATION.md`
- `docs/AI_INTELLIGENCE_EXPANSION_STATUS.md`

Recorded design safeguards:

- External provider calls are disabled by default with `AI_EXTERNAL_PROVIDER_ENABLED=false`.
- Existing verified-metrics validation remains in place.
- Provider failures return a generic service error rather than exposing provider payloads.
- Provider credentials are backend-only.
- Phase 2 and Phase 3 remain queued until earlier gates pass.

**Verification status at document creation:** Phase 1 is not formally accepted. Backend lint, provider tests, full backend regression suite and staging smoke test still require execution and evidence. Do not claim Phase 1 complete until these checks pass.

### Cloudflare statement-worker validation

GitHub Actions is not the deployment/validation platform for this project. Statement-worker validation and deployment must use Cloudflare Workers Builds.

A Cloudflare Workers Builds configuration guide is recorded at:

`docs/CLOUDFLARE_STATEMENT_WORKER_BUILDS.md`

The guide must be applied to a **staging Worker only**. Do not use a production Worker or production branch for this AI expansion. Confirm the dedicated staging statement-jobs Worker name and its staging-only bindings before connecting or deploying.

### Environment status

- Frontend staging Worker: `ipile-web-staging`.
- Neon staging branch: `br-bitter-term-bex566zc`.
- Render staging services must be selected explicitly for all backend deployment/testing.
- Production resources are out of scope for this implementation until explicit release approval.

---

## 17. Definition of done for every phase

A phase is complete only when all of the following are true:

1. Its scope and deliverables are implemented.
2. Its unit tests pass.
3. Its integration tests pass.
4. Relevant regression tests pass.
5. Security, privacy and permission checks pass for that phase.
6. Staging deployment/build succeeds where applicable.
7. Staging smoke tests pass.
8. Logs and evidence are reviewed.
9. Documentation and this status section are updated.
10. The phase is explicitly marked **ACCEPTED** before work begins on the next phase.

A commit, open pull request, successful frontend build or successful provider response alone is not phase acceptance.

---

## 18. Production release gate — separate approval required

Production is deliberately excluded from the implementation roadmap.

Before any production release, require a separate release review covering:

- explicit owner approval
- all six phases accepted
- security and privacy review
- regulatory and partner review where applicable
- production secrets and provider settings reviewed
- database migration and rollback plan
- Cloudflare production build/deployment plan
- Render production deployment plan
- Neon production migration plan
- monitoring, alerting and incident response
- post-deployment smoke tests

**No production deployment, migration, provider enablement or configuration change is authorised by this document.**

---

## 19. Engineering operating rules

- Work in small, reviewable changes.
- Keep the AI expansion separate from completed roadmap work.
- Inspect the current repository before changing architecture or duplicating existing services.
- Prefer extending existing services over creating parallel implementations.
- Keep provider integrations behind the abstraction.
- Keep deterministic financial logic outside the LLM.
- Keep privacy enforcement server-side and fail closed.
- Use staging resources and synthetic/test data.
- Record test commands, results and evidence.
- Never claim a test or deployment succeeded unless it was actually run and verified.
- Never move to the next phase before the current phase is accepted.
- Never deploy to production without explicit approval.

---

## 20. Reference decision

The permanent architectural direction is:

> **Build one IPÌLẸ̀ Intelligence Platform, powered by IPÌLẸ̀-owned financial data, privacy controls, context, deterministic tools and decision-support workflows, with OpenAI and Gemini as interchangeable reasoning providers. Build, test and validate every phase in staging first. Production remains untouched until a separate explicit release approval.**

This document is the working source of truth for implementation sequencing, architecture, safeguards and acceptance criteria. Update it as decisions are made and evidence is produced.