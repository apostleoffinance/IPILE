# IPÌLẸ̀ — Next Build Direction
## AI-Powered Financial Intelligence Platform

**Document purpose:** Establish the product vision, domain structure, architectural principles and strategic build direction for the next evolution of IPÌLẸ̀.

**Status:** Proposed product direction  
**Product:** IPÌLẸ̀  
**Positioning:** The AI-powered operating system for your financial life.

---

## 1. Product vision

IPÌLẸ̀ is an AI-powered financial intelligence platform that helps individuals, families and businesses understand, plan, grow and manage their financial lives.

The platform brings together financial visibility, planning, wealth management, intelligent decision-making and financial service integrations in one connected experience.

IPÌLẸ̀ should evolve beyond a household budgeting application into a unified platform capable of supporting the complete financial lifecycle — from earning and spending to saving, investing and wealth management.

### Product promise

> Your Financial Life. Intelligently Managed.

IPÌLẸ̀ should not merely report where money went. It should help customers understand their financial position, determine what to do next, make better decisions and, where appropriately authorised, coordinate financial actions through connected providers.

---

## 2. Product architecture: five interconnected domains

IPÌLẸ̀ will be organised around five product domains. These are not five independent applications; they are integrated capabilities within one platform, sharing a common identity, financial data model, permissions framework and intelligence layer.

| Product domain | Responsibility | Core capabilities |
|---|---|---|
| **IPÌLẸ̀ Money** | Income, expenses, budgeting and cash flow | Financial accounts, transactions, income and expense tracking, budgeting, cash-flow visibility and financial activity |
| **IPÌLẸ̀ Plan** | Obligations, allocation, savings and goals | Recurring commitments, obligations, financial priorities, allocation, savings plans, goals and safe-to-spend decisions |
| **IPÌLẸ̀ Wealth** | Investments, asset allocation and portfolio management | Investment accounts, asset registry, portfolio aggregation, asset allocation, performance, diversification, risk monitoring and rebalancing |
| **IPÌLẸ̀ Intelligence** | AI agents, financial planning and decision intelligence | Financial analysis, forecasting, recommendations, scenario modelling, specialised agents and authorised workflow orchestration |
| **IPÌLẸ̀ Connect** | Banks, brokers, savings providers and investment partners | Bank connectivity, broker and exchange integrations, savings providers, asset managers, market data and partner APIs |

### 2.1 IPÌLẸ̀ Money — Understand your money

**Mission:** Give customers a reliable, consolidated view of their financial activity and liquidity.

Core capabilities:
- Financial account management and aggregation.
- Income and expense tracking.
- Transaction categorisation and enrichment.
- Cash-flow analysis and forecasting.
- Budgets and spending analysis.
- Bank statement import, extraction and reconciliation.
- Household and business financial visibility.
- Financial activity timelines and reporting.

### 2.2 IPÌLẸ̀ Plan — Make your money work

**Mission:** Turn financial information into practical plans, priorities and resource allocation decisions.

Core capabilities:
- Recurring obligations and payment schedules.
- Household and business commitments.
- Savings plans and contribution schedules.
- Financial goals and milestones.
- Allocation rules and protected funds.
- Safe-to-Spend calculations.
- Debt and repayment planning.
- Scenario planning and financial projections.
- Progress monitoring and plan adjustments.

### 2.3 IPÌLẸ̀ Wealth — Build and manage wealth

**Mission:** Help customers understand, construct and manage their wealth across asset classes and providers.

Core capabilities:
- Consolidated investment and asset accounts.
- Asset and liability registry.
- Multi-asset portfolio aggregation.
- Portfolio performance and attribution.
- Asset allocation and diversification analysis.
- Investment research and market intelligence.
- Risk, exposure, concentration and drawdown monitoring.
- Rebalancing recommendations and mandate management.
- Investment goals and long-term wealth projections.
- Approved investment execution through connected partners.

The Wealth domain must evolve beyond the current emphasis on net-worth and asset tracking into genuine portfolio intelligence and management.

### 2.4 IPÌLẸ̀ Intelligence — Think and decide intelligently

**Mission:** Provide the intelligence layer that understands the customer's financial position and helps coordinate better financial decisions across every domain.

IPÌLẸ̀ Intelligence should not be a generic chatbot. It should be a coordinated system of specialised agents operating on shared, permissioned financial context.

Proposed agents:

| Agent | Responsibility |
|---|---|
| **Financial Analyst** | Understands and explains the customer's consolidated financial position |
| **Cash Flow Agent** | Monitors income, expenses, liquidity and upcoming cash-flow changes |
| **Budget Agent** | Identifies spending patterns and recommends budget adjustments |
| **Financial Planner** | Develops and monitors financial plans, obligations and goals |
| **Wealth Manager Agent** | Analyses portfolios, allocation, diversification and performance |
| **Investment Research Agent** | Researches stocks, bonds, ETFs, crypto and other supported asset classes |
| **Risk Agent** | Monitors concentration, volatility, drawdowns, liquidity and portfolio exposure |
| **Execution Agent** | Coordinates permitted and explicitly authorised transactions through connected providers |

The intelligence layer should support:
- Personalised financial insights.
- Predictive cash-flow and wealth forecasts.
- What-if analysis and scenario modelling.
- Goal-based financial planning.
- Investment research and portfolio recommendations.
- Proactive alerts and anomaly detection.
- Multi-agent task delegation and orchestration.
- User-approved financial workflows.
- Explanations and audit trails for recommendations and actions.

### 2.5 IPÌLẸ̀ Connect — Connect your financial world

**Mission:** Provide the integrations and partner infrastructure that make the platform useful across financial institutions, products and markets.

Core integration categories:
- Banks and open-banking providers.
- Savings and deposit providers.
- Brokers and investment platforms.
- Stock, bond and ETF providers.
- Crypto exchanges and custodians.
- Asset managers and wealth platforms.
- Market-data and financial research providers.
- Payment and transaction infrastructure.

Connect should use provider adapters and a consistent internal integration model so that adding a provider does not require redesigning the core product.

---

## 3. How the domains work together

The five domains form one continuous financial intelligence cycle:

1. **Connect** brings in financial information and provides access to external financial services.
2. **Money** consolidates and interprets income, spending, balances and cash flow.
3. **Plan** determines obligations, priorities, allocations, savings and goals.
4. **Wealth** monitors and manages assets and investment portfolios.
5. **Intelligence** analyses the complete financial picture and coordinates insights, recommendations and authorised actions across all domains.

Intelligence is not merely the final step. It is a cross-cutting layer that operates throughout the platform.

### Example customer journey

A customer receives income into a connected bank account.

- Money recognises and categorises the income.
- Plan accounts for upcoming obligations, savings commitments and protected funds.
- The Safe-to-Spend engine calculates the amount available for discretionary use.
- Wealth evaluates the customer's investment goals, existing portfolio and available investment capacity.
- Intelligence explains the customer's position and may recommend an allocation.
- If the customer has an appropriate mandate, Connect routes an approved transaction to a supported provider.
- The resulting transaction and portfolio change flow back into Money and Wealth.

This cycle should be transparent, explainable and auditable.

---

## 4. Target customers and markets

IPÌLẸ̀ should support three broad customer segments.

### Retail individuals
People who need help managing income, spending, savings, financial goals and investments.

### Families and households
Couples and families coordinating shared finances, obligations, budgets, goals and long-term wealth.

### Sophisticated investors and high-net-worth customers
Customers who need consolidated multi-asset portfolios, investment intelligence, allocation analysis, risk monitoring and more advanced financial management.

### Geographic strategy

**Emerging markets**
- Start with Nigeria and expand into other African markets.
- Support fragmented financial relationships, multiple income sources, local banking providers and locally relevant financial products.
- Design for the realities of variable income, household obligations and multiple currencies.

**Global markets**
- Support international financial accounts and investment products through partners.
- Expand into global stocks, bonds, ETFs, funds and supported digital assets.
- Build a provider-independent architecture that can support multiple jurisdictions.

Market availability, product eligibility and execution capabilities must be determined by the relevant provider and applicable regulation in each jurisdiction.

---

## 5. Core product and engineering principles

### 5.1 One platform, five domains

Do not build five disconnected applications. Build one coherent product with five clearly defined domains and consistent navigation, identity, permissions and user experience.

### 5.2 One unified financial data model

The platform should maintain a consistent representation of:
- Users, households, organisations and permissions.
- Financial institutions and connected accounts.
- Transactions, balances, currencies and cash flows.
- Budgets, obligations, allocations and goals.
- Assets, liabilities, holdings and investment portfolios.
- Financial plans, mandates, recommendations and decisions.
- External providers, integrations and execution records.

Domain boundaries should remain clear while allowing controlled sharing of financial context.

### 5.3 Intelligence across the platform

AI should have access only to the financial context required for a task and permitted by the customer. Agents should use shared definitions and verified financial metrics rather than independently inventing or recalculating important financial facts.

### 5.4 Deterministic financial engines

AI should interpret, explain, plan and coordinate. Deterministic services should own calculations and enforce:
- Balance and cash-flow calculations.
- Safe-to-Spend and allocation rules.
- Portfolio valuation and performance calculations.
- Risk limits and eligibility constraints.
- Transaction validation and execution controls.

Financial calculations must be reproducible, testable and traceable.

### 5.5 Human control and authorised autonomy

Autonomous workflows must operate within explicit user mandates and configurable limits.

The platform should distinguish between:
- Read-only analysis.
- Recommendations.
- User-approved actions.
- Pre-authorised recurring actions within a mandate.
- Actions requiring additional confirmation or review.

Every consequential action should have an audit trail showing the instruction, authorisation, checks, provider response and outcome.

### 5.6 Security, privacy and compliance by design

- Apply least-privilege access and tenant isolation.
- Encrypt sensitive data in transit and at rest.
- Keep provider credentials and secrets server-side.
- Apply consent and data-retention controls.
- Maintain auditable records of recommendations and actions.
- Use regulated financial partners for custody, brokerage, investment execution and other regulated activities where required.
- Do not imply that IPÌLẸ̀ itself holds or manages customer funds unless the relevant legal and regulatory arrangements expressly permit it.

---

## 6. Recommended target architecture

The target architecture should evolve the existing codebase incrementally rather than replace working foundations without a clear reason.

### Product layers

| Layer | Responsibility |
|---|---|
| **Experience layer** | Unified web and mobile experiences across Money, Plan, Wealth, Intelligence and Connect |
| **Domain services** | Business capabilities and workflows for each product domain |
| **Financial engines** | Deterministic calculations for cash flow, allocation, planning, valuation, performance and risk |
| **Intelligence orchestration** | Agent routing, context assembly, tool permissions, planning and workflow coordination |
| **Integration layer** | Provider adapters, bank connectivity, broker APIs, market data and partner services |
| **Data and event layer** | Unified financial records, audit events, provider events and reliable background processing |
| **Security and governance** | Identity, tenancy, consent, permissions, policy enforcement and auditability |

### Architectural guidance

- Preserve the existing modular application structure while domain boundaries are clarified.
- Avoid premature decomposition into microservices.
- Establish explicit interfaces between domain services and financial engines.
- Introduce event-driven workflows where asynchronous provider activity and reconciliation require them.
- Standardise provider adapters and normalised financial data contracts.
- Treat AI agents as consumers of governed tools and domain services, not as unrestricted database or transaction operators.
- Keep financial execution separate from recommendation generation.

---

## 7. Existing foundation and capability gaps

The current IPÌLẸ̀ repository provides a useful starting point. Existing capabilities include household and account foundations, transactions, income and expenses, budgeting, obligations, allocations, Safe-to-Spend logic, goals, wealth tracking, business finance, analytics, data imports and an initial AI analyst.

These capabilities should be assessed and reused where they meet the target architecture.

| Domain | Existing foundation | Required evolution |
|---|---|---|
| **Money** | Accounts, transactions, income, expenses, budgets and imports | More complete account aggregation, normalised cash flow, provider synchronisation and forecasting |
| **Plan** | Obligations, allocations, goals and Safe-to-Spend | More advanced planning, savings automation, debt strategies and scenario-based allocation |
| **Wealth** | Assets, liabilities, net worth and investment tracking | Holdings and portfolio aggregation, multi-asset analytics, research, risk, allocation and partner execution |
| **Intelligence** | AI analyst, financial metrics and initial provider abstraction | Governed multi-agent orchestration, privacy gateway, context engine, forecasting, proactive intelligence and controlled actions |
| **Connect** | Existing banking connectivity, statement imports and processing integrations | Expandable bank, broker, exchange, savings, market-data and investment-provider adapters |

**Important distinction:** Existing wealth tracking is not equivalent to portfolio management. An investment type such as crypto in an asset record does not establish crypto trading, custody or execution capability. Similarly, an AI analyst is not yet an autonomous financial management system.

Implementation status must be verified against the current repository and deployed environments before each capability is treated as production-ready.

---

## 8. Proposed build roadmap

The following roadmap is a strategic sequence, not a claim that the work has already been implemented. Each phase should begin with a repository audit, explicit acceptance criteria and testable deliverables.

### Phase 0 — Product and architecture alignment

- Adopt the five-domain product model.
- Audit existing routes, modules, database models, APIs, workers and integrations.
- Map existing capabilities to the target domains.
- Identify duplicated concepts and inconsistent financial data definitions.
- Define domain ownership, shared contracts and permission boundaries.
- Update product specification, architecture documentation and implementation roadmap.

**Exit criteria:** Approved product specification, capability map, target architecture and prioritised backlog.

### Phase 1 — Strengthen the financial foundation

- Consolidate the financial account and transaction model.
- Improve account synchronisation, reconciliation and data quality.
- Standardise currencies, timestamps, balances and transaction states.
- Strengthen household and organisation permissions.
- Establish reliable financial event and audit records.
- Verify production backup, restore, monitoring, privacy and operational readiness.

**Exit criteria:** Reliable, explainable and auditable financial data foundation.

### Phase 2 — Complete IPÌLẸ̀ Money and Plan

- Improve consolidated cash-flow visibility.
- Build forward-looking cash-flow forecasts.
- Strengthen recurring obligation detection and management.
- Extend savings and allocation workflows.
- Improve goal tracking and scenario planning.
- Make Safe-to-Spend calculations transparent and testable.

**Exit criteria:** Customers can understand their financial position and create actionable financial plans from reliable data.

### Phase 3 — Build IPÌLẸ̀ Wealth

- Define a unified asset, account, holding and portfolio model.
- Add investment account and holdings aggregation.
- Integrate relevant market-data providers.
- Implement portfolio valuation and performance analytics.
- Build allocation, diversification and concentration analysis.
- Add investment risk metrics and monitoring.
- Introduce portfolio recommendations and rebalancing proposals.

**Exit criteria:** Customers can view and analyse a consolidated portfolio across supported asset classes and providers.

### Phase 4 — Build IPÌLẸ̀ Intelligence

- Complete the AI privacy and financial context gateway.
- Establish governed tools for domain services and financial engines.
- Build the financial analyst and cash-flow agents.
- Add planning, budget and wealth intelligence agents.
- Implement scenario analysis and proactive insights.
- Add agent orchestration, evaluation, observability and audit trails.
- Validate outputs against deterministic financial calculations.

**Exit criteria:** Agents produce useful, grounded and explainable financial intelligence without bypassing financial controls.

### Phase 5 — Expand IPÌLẸ̀ Connect

- Standardise provider adapter contracts.
- Expand bank and open-finance integrations.
- Evaluate savings and investment partners.
- Integrate brokers and supported exchanges.
- Add provider health, reconciliation and failure-handling workflows.
- Implement consent, account linking and revocation journeys.

**Exit criteria:** Customers can securely connect supported financial providers through a consistent integration experience.

### Phase 6 — Controlled financial automation

- Introduce explicit investment mandates and risk profiles.
- Define customer-configurable limits and permitted actions.
- Build approval, confirmation and execution workflows.
- Integrate with regulated providers for eligible transactions.
- Add idempotency, reconciliation, exception handling and rollback/compensation procedures.
- Monitor all actions and provide clear customer controls to pause or revoke mandates.

**Exit criteria:** Only explicitly authorised actions can be executed, within enforceable limits and with complete auditability.

### Phase 7 — Scale across customer segments and markets

- Improve multi-currency and multi-jurisdiction support.
- Add advanced household and wealth-management experiences.
- Expand provider and asset-class coverage.
- Introduce capabilities for sophisticated and high-net-worth customers.
- Establish jurisdiction-specific product eligibility and compliance controls.

**Exit criteria:** A scalable platform with clearly supported markets, providers and customer segments.

---

## 9. Key strategic decisions

The following decisions should guide implementation:

1. **One integrated platform:** Five product domains, one customer experience.
2. **Intelligence as a cross-cutting layer:** AI supports every domain rather than living only in a chat interface.
3. **Wealth is a major product domain:** Move beyond net-worth tracking into portfolio intelligence and management.
4. **Provider-independent infrastructure:** Avoid hard-coding the platform around one bank, broker or exchange.
5. **Deterministic financial correctness:** AI must not be the source of truth for balances, valuations, calculations or execution constraints.
6. **Mandate-based autonomy:** Users define what the platform may do, under which conditions and within what limits.
7. **Partner-led regulated execution:** Use appropriately authorised providers for custody and regulated financial services.
8. **Incremental evolution:** Reuse and strengthen the existing IPÌLẸ̀ foundation; do not rewrite functioning modules without evidence.

---

## 10. Definition of the product

> **IPÌLẸ̀ is the AI-powered operating system for your financial life.**
>
> It connects your money, financial plans, investments and financial relationships into one intelligent platform. It helps you understand where you stand, decide what to do next, build and manage wealth, and coordinate authorised financial actions through connected providers.

The long-term ambition is to move from financial visibility to financial intelligence, and from financial intelligence to safely governed financial management.

**One platform. Five domains. One connected financial intelligence layer.**
