# IPÌLẸ̀ --- WhatsApp-First Financial Operating Layer

**Document status:** Target architecture and implementation direction\
**Date:** 28 December 2026

## 1. Executive summary

IPÌLẸ̀ is intended to evolve into a conversational financial operating
layer. Users should be able to interact with it through WhatsApp using
text and voice notes, update household financial records, ask questions,
receive financial intelligence, and eventually initiate approved
transactions, savings and investment instructions, and
portfolio-management workflows.

The core architectural principle is:

> **One IPÌLẸ̀ financial core, multiple interaction channels and external
> financial providers.**

WhatsApp is an interaction channel---not a separate financial system and
not the system of record. The existing IPÌLẸ̀ backend, database,
authorization model, deterministic financial services, and intelligence
layer remain authoritative. The web application and WhatsApp must read
and update the same financial records.

## 2. Target architecture

``` mermaid
flowchart TB
    U[User] --> WA[WhatsApp]
    U --> WEB[IPÌLẸ̀ Web App]
    WA --> META[WhatsApp Business Platform]
    META --> WH[Webhook and WhatsApp Channel Adapter]
    WEB --> API[IPÌLẸ̀ Backend API]
    WH --> API
    API --> AUTH[Identity, Household Context and Permissions]
    AUTH --> ORCH[Conversation and Intent Orchestrator]
    ORCH --> VOICE[Voice and Media Processing]
    ORCH --> AI[AI Interpretation and Response Layer]
    ORCH --> DOMAIN[Financial Domain Services]
    DOMAIN --> DB[(Neon Postgres)]
    DOMAIN --> INTEL[Financial Intelligence Services]
    INTEL --> DB
    ORCH --> ACTION[Action Authorization and Execution Gateway]
    ACTION --> AUDIT[Transaction and Audit Records]
    ACTION --> PROVIDERS[External Provider Adapters]
    PROVIDERS --> CW[Cowrywise]
    PROVIDERS --> TR[Trove]
    PROVIDERS --> PG[PiggyVest]
    ORCH --> OUT[WhatsApp Outbound Delivery]
    OUT --> META
```

This is the target design, not a claim that all components already
exist.

### Architectural layers

  -----------------------------------------------------------------------
  Layer                               Responsibility
  ----------------------------------- -----------------------------------
  Interaction channels                WhatsApp, web application, and
                                      future channels

  Channel adapters                    Convert channel-specific events
                                      into internal IPÌLẸ̀ requests

  Identity and access                 Resolve user, household, role,
                                      permissions, and consent

  Conversation orchestration          Manage state, classify intent, call
                                      approved tools, and construct
                                      responses

  AI and language services            Interpret text, transcribe voice,
                                      explain results, and clarify
                                      ambiguity

  Financial domain services           Validate and execute deterministic
                                      financial operations

  Financial intelligence              Safe-to-Spend, forecasts, household
                                      health, scenarios, and insights

  Action gateway                      Enforce approval, limits,
                                      idempotency, execution controls,
                                      and audit

  Provider adapters                   Integrate external banks, savings
                                      products, and investment platforms

  Data and audit                      Store authoritative records,
                                      provider references, consent, and
                                      action history
  -----------------------------------------------------------------------

## 3. WhatsApp channel integration

Use the WhatsApp Business Platform (typically Cloud API) as the
transport layer. A dedicated WhatsApp adapter should:

1.  Receive inbound webhook events.
2.  Verify webhook authenticity and provider requirements.
3.  Normalize text, audio, image, document, and interactive messages.
4.  Deduplicate events using provider message identifiers.
5.  Resolve the sender to a verified IPÌLẸ̀ identity.
6.  Pass the normalized request to the conversation orchestrator.
7.  Deliver responses through the WhatsApp API, respecting current
    messaging and template rules.

The adapter must not contain financial calculations or direct
database-write logic.

### Identity linking

A WhatsApp number must be securely linked to an IPÌLẸ̀ account. A
proposed flow:

1.  User starts a conversation with the official IPÌLẸ̀ WhatsApp account.
2.  IPÌLẸ̀ explains the service and obtains the necessary consent.
3.  User authenticates through a secure IPÌLẸ̀ web/app flow or another
    approved verification process.
4.  IPÌLẸ̀ links the verified user to the WhatsApp identifier.
5.  Every request resolves household membership and role permissions.
6.  Users can revoke or replace linked channels through account
    settings.

A phone number alone must not authorize sensitive financial actions.
Account recovery, lost phones, changed numbers, and channel revocation
need explicit flows.

## 4. Voice-note processing

Voice notes should enter a controlled processing pipeline:

``` mermaid
flowchart TD
    A[WhatsApp voice note] --> B[Verify and identify event]
    B --> C[Retrieve media securely]
    C --> D[Validate file and duration]
    D --> E[Speech-to-text]
    E --> F[Intent and language interpretation]
    F --> G[Extract candidate financial fields]
    G --> H{Clear and complete?}
    H -- No --> I[Ask clarification]
    H -- Yes --> J[Show proposed change]
    J --> K[User confirms or edits]
    K --> L[Domain validation]
    L --> M[Persist authorized change]
    M --> N[Send confirmation]
```

Example: a user says, "I spent twelve thousand naira on groceries this
afternoon."

IPÌLẸ̀ should transcribe the note, identify a likely expense, extract
amount/category/date, resolve the household context, ask for missing
details, show a confirmation summary, and then save through the existing
transaction service.

Do not silently turn uncertain speech into a committed financial record.
Plan for Nigerian English, accents, Pidgin and other supported
languages, background noise, spoken currency amounts, corrections, and
media-retention controls.

## 5. Conversation orchestration and AI

The orchestrator coordinates the channel, AI, permissions, and financial
services. It should:

-   Maintain conversation and request state.
-   Resolve user and household context.
-   Classify intent and select approved capabilities.
-   Ask for missing information.
-   Enforce permissions before tool calls.
-   Require confirmation where appropriate.
-   Format WhatsApp-friendly responses.
-   Record trace and audit information.

### Separation of AI and financial authority

The AI may interpret requests, explain calculations, summarize records,
and recommend next steps. It must not invent authoritative balances,
calculate financial truth independently, or directly write to financial
tables.

Preferred execution pattern:

1.  AI interprets the request.
2.  Orchestrator checks identity, context, and permissions.
3.  A deterministic IPÌLẸ̀ service validates and performs the operation.
4.  The service returns structured results.
5.  AI explains those results.
6.  The system records the request and outcome.

### Reuse existing intelligence

The WhatsApp channel should reuse existing IPÌLẸ̀ capabilities rather
than build a parallel intelligence engine.

  -----------------------------------------------------------------------
  Capability                          WhatsApp experience
  ----------------------------------- -----------------------------------
  Unified Financial Intelligence      Answer questions using governed
  Context                             household context

  Safe-to-Spend                       "How much can I safely spend this
                                      week?"

  Scenario simulation                 Test hypothetical purchases,
                                      income, or expenses

  Cash-flow forecast                  Explain upcoming cash positions,
                                      bills, and shortfalls

  Household financial health          Explain trends, strengths, and
                                      risks

  Forecast-aware intelligence         Provide contextual explanations and
                                      recommendations
  -----------------------------------------------------------------------

## 6. Conversational financial data updates

Initially support structured, low-risk recordkeeping:

  -----------------------------------------------------------------------
  Intent                  Example                 Handling
  ----------------------- ----------------------- -----------------------
  Record income           "I received ₦250,000    Extract, confirm,
                          salary."                validate, save

  Record expense          "I spent ₦8,500 on      Extract, confirm,
                          fuel."                  validate, save

  Record transfer         "I moved ₦50,000 to     Clarify
                          savings."               source/destination,
                                                  then confirm

  Add obligation          "Our electricity bill   Extract dates and
                          is due next Friday."    amount; clarify if
                                                  needed

  Update budget           "Increase our food      Confirm and apply role
                          budget to ₦90,000."     checks

  Ask a question          "How much did we spend  Read-only query
                          last month?"            

  Ask about a forecast    "Will we have enough    Call forecast/scenario
                          for rent?"              service

  Add a goal              "Help us save ₦1m by    Clarify target and plan
                          June."                  
  -----------------------------------------------------------------------

Use a proposed-change pattern. For example:

``` json
{
  "intent": "record_expense",
  "amount": 8500,
  "currency": "NGN",
  "category": "fuel",
  "transaction_date": "2026-12-28",
  "status": "awaiting_confirmation"
}
```

The domain service validates the final request and persists it. The
language model must never issue arbitrary database writes. Support
corrections, reversals, and audit history rather than silently
overwriting financial history.

## 7. Transactions, savings, and investments

These are later-stage capabilities. Design the architecture for them
now, but do not enable them merely because WhatsApp messaging is live.

Introduce an **Action Authorization and Execution Gateway** for every
consequential financial action. It should enforce:

-   Authentication and step-up verification.
-   Household role and mandate checks.
-   Provider connection and account ownership.
-   Transaction limits and product restrictions.
-   Explicit confirmation of final action details.
-   Idempotency keys to prevent duplicate execution.
-   Provider response handling and reconciliation.
-   Audit records for requested, approved, submitted, completed, failed,
    and reversed actions.

The AI may prepare and explain an instruction. It must not approve or
execute it.

### Example future investment flow

1.  User requests an investment instruction.
2.  IPÌLẸ̀ resolves the user and linked provider account.
3.  The system identifies the intended product and checks availability.
4.  It retrieves current terms, fees, risks, and disclosures.
5.  It validates amount, limits, and eligibility.
6.  It presents an order preview.
7.  User explicitly confirms through an approved authorization method.
8.  The provider adapter submits the instruction.
9.  IPÌLẸ̀ stores the provider reference and execution status.
10. The system reconciles the result and notifies the user.

Distinguish an instruction being submitted from an order being accepted,
executed, settled, or reflected in a portfolio.

## 8. External provider integrations

The long-term vision includes providers such as **Cowrywise, Trove, and
PiggyVest**, followed by other banks, brokers, savings providers, and
investment platforms.

Use a provider-adapter pattern so provider-specific APIs do not spread
throughout the IPÌLẸ̀ core.

Conceptual contract:

``` text
ProviderAdapter
  ├── connect_account()
  ├── refresh_connection()
  ├── get_accounts()
  ├── get_balances()
  ├── get_transactions()
  ├── get_holdings()
  ├── get_investment_products()
  ├── create_instruction()
  ├── get_instruction_status()
  └── disconnect_account()
```

Not every provider will support every operation. Each adapter must
declare its actual capabilities.

Before implementing a provider, verify API availability, partnership
requirements, permitted use cases, authentication, consent, rate limits,
webhooks, data freshness, reconciliation support, and regulatory
requirements. Do not assume that a provider offers a public API or
permits transaction initiation. If a supported API is unavailable, use
an approved handoff or deep link where appropriate---not an unsupported
automation workaround.

Maintain normalized internal representations of external accounts,
balances, transactions, holdings, orders, and provider references.
Preserve source attribution and provider-specific identifiers.

## 9. Proposed backend module boundaries

The repository should be inspected before implementation. The following
is a target module map, not a claim that these files already exist.

``` text
backend/app/
  channels/
    whatsapp/
      webhook.py
      verification.py
      inbound.py
      outbound.py
      normalization.py
      identity_linking.py
  conversations/
    orchestrator.py
    session_service.py
    intent_router.py
    confirmation_service.py
    response_formatter.py
  media/
    whatsapp_media.py
    audio_validation.py
    transcription.py
  assistant/
    tools/
    policies/
  services/
    financial_intelligence_context.py
    safe_to_spend.py
    cash_flow_forecast.py
    household_health.py
    scenario_simulation.py
  actions/
    authorization.py
    approvals.py
    idempotency.py
    execution.py
    reconciliation.py
  providers/
    base.py
    cowrywise/
    trove/
    piggyvest/
  audit/
    events.py
    records.py
```

Keep the existing versioned backend API as the core contract. The
WhatsApp webhook is channel-specific ingress; financial operations
should call the same application/domain services as authenticated web
requests. Reuse existing routes and services where they already provide
the required contract.

## 10. Data model concepts to assess

Review the existing Neon schema before creating migrations. Potential
concepts include:

  -----------------------------------------------------------------------
  Concept                             Purpose
  ----------------------------------- -----------------------------------
  `channel_identities`                Link WhatsApp sender identifiers to
                                      IPÌLẸ̀ users

  `conversations`                     Track channel conversation state

  `channel_messages`                  Store normalized message metadata
                                      and provider IDs

  `media_assets`                      Track secure media references and
                                      retention

  `message_processing_jobs`           Track asynchronous processing

  `action_requests`                   Store proposed actions and status

  `action_approvals`                  Record explicit approvals and
                                      authorization context

  `provider_connections`              Store connection metadata and
                                      consent

  `external_accounts`                 Normalize connected accounts

  `external_transactions`             Store synchronized provider
                                      transactions

  `external_holdings`                 Store provider-reported holdings

  `provider_instructions`             Track provider-side
                                      orders/instructions

  `audit_events`                      Preserve traceable security and
                                      financial action history
  -----------------------------------------------------------------------

Use exact decimal values for money, stable internal IDs, unique provider
message IDs, idempotency keys, consistent timestamps, encrypted secrets,
and explicit retention policies. Avoid storing tokens in ordinary
message or audit payloads.

## 11. Security, privacy, and compliance

WhatsApp availability must not weaken IPÌLẸ̀'s security model.

Minimum controls:

1.  Verified account linking and channel revocation.
2.  Household role and permission checks on every request.
3.  Step-up verification for sensitive actions.
4.  Explicit confirmation showing amount, destination, provider,
    product, fees, and terms.
5.  Idempotency and duplicate-event protection.
6.  Webhook authenticity verification.
7.  Managed secrets and redacted logs.
8.  Data minimization and audio/transcript retention policies.
9.  Encryption in transit and at rest.
10. Traceable audit records.
11. Rate limits, abuse detection, and safe support escalation.

Before enabling payments, savings, investment distribution, investment
advice, or portfolio execution, obtain a Nigeria-specific legal and
regulatory assessment. Requirements depend on the exact service, custody
and movement of funds, advice provided, provider relationships, and
products offered. A technology integration does not itself authorize a
financial service.

## 12. Reliability and deployment

WhatsApp webhooks may be retried, events may arrive more than once, and
audio processing may take time. Use asynchronous processing for work
that should not block webhook acknowledgement.

Recommended flow:

1.  Verify and accept webhook.
2.  Persist inbound event with unique provider message ID.
3.  Acknowledge promptly.
4.  Queue processing.
5.  Transcribe and interpret if needed.
6.  Call authorized domain service.
7.  Persist outcome and delivery state.
8.  Send response with safe retry behavior.

Use a durable queue/job system appropriate to the current
infrastructure; do not rely on an in-memory task for financial
workflows.

The current deployment foundation---Cloudflare frontend, Render backend,
and Neon Postgres---can support this evolution. A practical topology is:

``` text
WhatsApp Business Platform
        |
Webhook ingress (Cloudflare or Render)
        |
Render IPÌLẸ̀ backend
        |
        +---- Neon Postgres
        +---- Existing financial domain services
        +---- AI / transcription providers
        +---- Durable background worker
        +---- WhatsApp outbound API
        +---- Future provider adapters
```

Choose ingress and worker placement based on existing deployment
patterns, security, queue support, and operational cost. The web
frontend remains available; WhatsApp becomes another channel to the same
backend.

Monitor message receipt and processing latency, transcription failures,
clarification rates, duplicate events, domain-service failures, outbound
delivery, action status, provider synchronization freshness, and
end-to-end trace IDs. Logs must not contain raw audio, secrets, or
unnecessary personal financial data.

## 13. Phased implementation roadmap

### Phase A --- Complete and stabilize the financial core

Based on the current project context, unified financial context,
Safe-to-Spend/scenario simulation, and cash-flow forecasting have been
implemented. Forecast acceptance and staging verification remain
important. Forecast-aware explainable intelligence is the next
intelligence capability.

Deployment success alone is not proof that every acceptance test passed.

### Phase B --- WhatsApp foundation

-   Configure WhatsApp Business Platform and test environment.
-   Implement webhook verification and event ingestion.
-   Normalize inbound messages and deliver outbound responses.
-   Link WhatsApp identities to verified IPÌLẸ̀ users.
-   Enforce household roles and permissions.
-   Add deduplication, audit events, and monitoring.

**Exit criterion:** a verified user can securely link WhatsApp, send a
text message, and receive an IPÌLẸ̀ response without bypassing existing
access controls.

### Phase C --- Read-only intelligence on WhatsApp

-   Route questions to existing assistant tools.
-   Support financial context, Safe-to-Spend, health, and forecasts.
-   Explain deterministic results.
-   Ask clarifying questions when household context is ambiguous.

**Exit criterion:** WhatsApp returns grounded answers consistent with
the web experience.

### Phase D --- Conversational data entry and voice

-   Record income and expenses.
-   Add/update obligations, budgets, and goals.
-   Support corrections and reversals.
-   Add voice-note retrieval and transcription.
-   Require confirmation for extracted financial changes.
-   Test ambiguity, duplicate delivery, retries, and permissions.

**Exit criterion:** text and voice can update supported household
records through existing domain validation and audit controls.

### Phase E --- External account aggregation

-   Define provider adapter contracts.
-   Assess API and partnership access for each provider.
-   Implement the first approved read-only integration.
-   Add consent-based account linking.
-   Synchronize supported balances, transactions, and holdings.
-   Display source and freshness.

**Exit criterion:** supported external financial information is visible
in IPÌLẸ̀ with provenance and synchronization status.

### Phase F --- Controlled transactions and investment instructions

-   Implement action requests and approvals.
-   Add step-up authentication and limits.
-   Add idempotent execution and reconciliation.
-   Integrate only providers that support the required operations.
-   Provide previews, fees, disclosures, and status tracking.
-   Complete legal, compliance, security, and operational reviews.

**Exit criterion:** only approved and explicitly supported actions can
be initiated, with full traceability.

### Phase G --- Portfolio intelligence and management

-   Consolidated portfolio view.
-   Allocation, exposure, performance, and fee reporting.
-   Goal tracking and portfolio alerts.
-   Scenario analysis and proposed rebalancing.
-   Controlled execution of supported portfolio instructions.

**Exit criterion:** portfolio data is reconciled, calculations are
explainable, and execution remains behind the authorization gateway.

## 14. Recommended delivery order

1.  Stabilize financial domain services and acceptance tests.
2.  Build WhatsApp adapter and secure account linking.
3.  Expose read-only intelligence through WhatsApp.
4.  Add structured text-based recordkeeping.
5.  Add voice-note processing and confirmation.
6.  Add read-only external provider aggregation.
7.  Add controlled transactions and investment instructions.
8.  Add portfolio intelligence and governed portfolio actions.

Do not begin with a large autonomous financial agent. Deliver a small,
reliable vertical slice first:

> A linked IPÌLẸ̀ user sends "How much can I safely spend this week?" on
> WhatsApp. IPÌLẸ̀ resolves the verified channel identity and household,
> calls the existing Safe-to-Spend service, and replies with the actual
> result and a concise explanation.

Then extend the same architecture to more questions, recordkeeping, and
voice notes.

## 15. Architectural decisions to preserve

  -----------------------------------------------------------------------
  Decision                            Reason
  ----------------------------------- -----------------------------------
  WhatsApp is a channel, not a        Keeps web and WhatsApp data
  separate platform                   consistent

  Backend domain services remain      Prevents channel/AI code bypassing
  authoritative                       financial rules

  Deterministic services own          Makes results reproducible and
  calculations                        testable

  AI interprets, explains, and        Provides natural language without
  coordinates                         financial authority

  All channels use the same identity  Prevents weaker WhatsApp security
  and permissions                     

  Consequential actions use an action Centralizes approval, limits,
  gateway                             idempotency, and audit

  Provider integrations use adapters  Avoids coupling core logic to one
                                      provider

  Provider capabilities are explicit  Avoids assuming identical APIs

  External data includes source and   Makes aggregated views trustworthy
  freshness                           

  Voice-derived changes are validated Reduces transcription and
  and confirmed                       interpretation errors

  Web and WhatsApp share the same     Maintains one source of truth
  records                             

  Implementation is phased            Controls operational and financial
                                      risk
  -----------------------------------------------------------------------

## 16. Immediate engineering priorities

1.  Approve an architecture decision record for channel adapter,
    orchestration, identity, and action-gateway boundaries.
2.  Map existing FastAPI routes, assistant tools, user/household
    authorization, transaction services, and deployment configuration.
3.  Verify Meta Business Platform setup, webhook requirements, supported
    message types, template rules, and test-number workflow.
4.  Design secure WhatsApp account linking and revocation.
5.  Define channel-neutral inbound and outbound message contracts.
6.  Build a read-only vertical slice using one existing financial
    intelligence tool.
7.  Add acceptance tests for webhook verification, duplicate delivery,
    unauthorized senders, household roles, timeouts, retries, and
    sensitive-data redaction.

## 17. Final direction

IPÌLẸ̀ should evolve into a **multi-channel, AI-enabled household
financial platform with a governed financial action layer**.

-   **WhatsApp** is the conversational interface.
-   **The IPÌLẸ̀ backend** is the control plane and source of truth.
-   **Deterministic financial services** provide trusted calculations.
-   **AI** makes the system accessible through natural language and
    voice.
-   **Provider adapters** connect IPÌLẸ̀ to the wider financial
    ecosystem.
-   **The authorization and execution gateway** ensures financial
    actions are deliberate, permitted, traceable, and reconciled.

The intended progression is:

**Track household finances → Understand financial position → Forecast
and advise → Connect external accounts → Initiate approved financial
actions → Monitor and manage portfolios.**

Design for that destination from the beginning, while implementing it in
controlled, independently testable phases.