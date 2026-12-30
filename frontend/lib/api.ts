const API_URL = (
  process.env.NODE_ENV === "production"
    ? ""
    : process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/$/, "");

function requireApiUrl() {
  return API_URL;
}

export type User = {
  id: string;
  email: string;
  display_name: string;
  status: string;
  households?: HouseholdMembership[];
};

export type HouseholdMembership = {
  id: string;
  name: string;
  role: string;
  slug: string;
};

export type Household = {
  id: string;
  name: string;
  slug: string;
  base_currency: string;
  reporting_currency: string;
  timezone: string;
  country: string;
  fiscal_month_start_day: number;
  minimum_buffer_amount: string;
};

export type Member = {
  id: string;
  household_id: string;
  user_id: string | null;
  display_name: string;
  role: string;
  relationship: string;
  member_type: string;
  is_financial_contributor: boolean;
  permissions: { view_all_contributions: boolean; view_all_obligations: boolean };
};

export type Account = {
  id: string;
  name: string;
  type: string;
  currency: string;
  institution: string | null;
  current_balance: string;
  available_balance: string;
  is_protected: boolean;
  is_emergency: boolean;
  include_in_safe_to_spend: boolean;
  include_in_net_worth: boolean;
  status: string;
  access_scope: "shared" | "personal";
  owner_member_id: string | null;
};

export type Category = {
  id: string;
  name: string;
  kind: string;
};

export type IncomeSource = {
  id: string;
  name: string;
  type: string;
  expected_amount: string;
  frequency: string;
  is_active: boolean;
};

export type BillingSnapshot = {
  household_id: string;
  plan: string;
  plan_name: string;
  price_monthly: string;
  currency: string;
  billing_status: string;
  checkout_available: boolean;
  plans: Array<{ id: string; name: string; price_monthly: string; currency: string; description: string }>;
  subscription: {
    provider: string;
    plan: string;
    status: string;
    next_payment_date: string | null;
    current_period_end: string | null;
    cancel_at_period_end: boolean;
  } | null;
  recent_payments: Array<{
    reference: string;
    plan: string;
    amount: string;
    currency: string;
    status: string;
    paid_at: string | null;
    created_at: string | null;
  }>;
};

export type BillingCheckout = {
  reference: string;
  authorization_url: string | null;
  amount: string;
  currency: string;
  status: string;
};

export type IncomeSourceSummary = {
  period_start: string;
  period_end: string;
  currency: string;
  expected_monthly_total: string;
  expected_period_total: string;
  actual_received_total: string;
  unassigned_income: string;
  sources: Array<{
    source_id: string;
    name: string;
    type: string;
    frequency: string;
    active: boolean;
    expected_monthly: string;
    expected_period: string;
    actual_received: string;
    currency: string;
  }>;
  note: string;
};

export type Transaction = {
  id: string;
  account_id: string;
  counterparty_account_id: string | null;
  member_id: string | null;
  access_scope: "shared" | "personal";
  amount: string;
  currency: string;
  base_amount?: string | null;
  base_currency?: string | null;
  exchange_rate?: string | null;
  exchange_rate_date?: string | null;
  counterparty_amount?: string | null;
  counterparty_currency?: string | null;
  counterparty_base_amount?: string | null;
  type: string;
  category_id: string | null;
  date: string;
  merchant: string | null;
  description: string | null;
  status: string;
};

export type CalendarEvent = {
  id: string;
  kind: string;
  title: string;
  date: string;
  amount: string;
  status: string;
  coverage_label: string | null;
  obligation_id: string | null;
  occurrence_id: string | null;
};

export type GivingPolicy = {
  id: string;
  name: string;
  kind: string;
  monthly_limit: string | null;
  annual_limit: string | null;
  requires_dual_approval: boolean;
  monthly_used: string;
  annual_used: string;
  limit_breached: boolean;
  status: string;
};

export type GivingRecord = {
  id: string;
  kind: string;
  beneficiary: string | null;
  amount: string;
  date: string;
  status: string;
  limit_warning: string | null;
  transaction_id: string | null;
};

export type GivingSummary = {
  period_month: string;
  policies: GivingPolicy[];
  records: GivingRecord[];
  pending_approvals: GivingRecord[];
  total_posted_month: string;
  total_posted_year: string;
};

export type CashFlowDay = {
  date: string;
  income: string;
  expenses: string;
  giving: string;
  transfers_net: string;
  net: string;
  closing_cash: string;
};

export type CashFlow = {
  period_start: string;
  period_end: string;
  opening_cash: string;
  closing_cash: string;
  income: string;
  expenses: string;
  giving: string;
  transfers_net: string;
  surplus: string;
  daily: CashFlowDay[];
};

export type CashFlowForecastEvent = {
  date: string;
  kind: string;
  description: string;
  source: string;
  amount: string;
  cash_delta: string;
  projected_cash_after_event: string;
  projected_safe_to_spend_after_event: string;
  projected_spendable_after_buffer: string;
  funding_shortfall: boolean;
  minimum_buffer_breached: boolean;
};

export type CashFlowForecastMonth = {
  month: string;
  income: string;
  contributions: string;
  expenses: string;
  giving: string;
  obligations: string;
  inflows: string;
  outflows: string;
  net: string;
  opening_cash: string;
  closing_cash: string;
  opening_safe_to_spend: string;
  closing_safe_to_spend: string;
  closing_after_minimum_buffer: string;
  lowest_projected_safe_to_spend: string;
  event_count: number;
};

export type CashFlowForecast = {
  source: string;
  currency: string;
  cash_basis: string;
  as_of: string;
  horizon_days: number;
  horizon_end: string;
  opening_cash: string;
  opening_safe_to_spend: string;
  projected_closing_cash: string;
  projected_closing_safe_to_spend: string;
  projected_closing_after_minimum_buffer: string;
  lowest_projected_cash: string;
  lowest_projected_safe_to_spend: string;
  lowest_projected_after_minimum_buffer: string;
  funding_shortfall: boolean;
  minimum_buffer_breached: boolean;
  event_count: number;
  event_totals: Record<string, string>;
  monthly: CashFlowForecastMonth[];
  timeline: CashFlowForecastEvent[];
  timeline_truncated: boolean;
  safe_to_spend_context: Record<string, string>;
  contributions: Record<string, unknown>;
  coverage: Record<string, boolean | string>;
  warnings: string[];
  read_only: boolean;
  persisted: boolean;
};


export type ForecastIntelligenceEvidence = {
  evidence_ref: string;
  source_engine: string;
  source_field: string;
  value: string;
  currency: string;
  measure: string;
  effective_date: string | null;
  evidence_type: string;
  projection_status: string;
};
export type ForecastIntelligenceRisk = {
  risk_ref: string;
  rule_code: string;
  category: string;
  severity: string;
  status: string;
  title: string;
  explanation_text: string;
  start_date: string | null;
  end_date: string | null;
  affected_amount: string | null;
  currency: string;
  evidence_refs: string[];
  confidence: string;
  confidence_reasons: string[];
};
export type ForecastIntelligenceRecommendation = {
  recommendation_ref: string;
  category: string;
  recommendation_text: string;
  rationale_text: string;
  triggered_by_risk_ref: string;
  evidence_refs: string[];
  confidence: string;
  requires_user_decision: true;
  execution_status: "not_executed";
  read_only: true;
};
export type ForecastIntelligence = {
  schema_version: string;
  source_engine: string;
  as_of: string;
  currency: string;
  horizon_days: number;
  horizon_end: string;
  summary: {
    status: string;
    summary_text: string;
    funding_shortfall: boolean;
    minimum_buffer_breached: boolean;
    event_count: number;
  };
  coverage: {
    status: string;
    limitations: string[];
    excluded_foreign_currency_contributions: Record<string, string>;
    overlap_warnings: string[];
    coverage_note?: string | null;
  };
  risks: ForecastIntelligenceRisk[];
  trends: unknown[];
  recommendations: ForecastIntelligenceRecommendation[];
  evidence: ForecastIntelligenceEvidence[];
  read_only: true;
  persisted: false;
};

export type AllocationLine = {
  id: string;
  rule_id: string | null;
  name: string;
  requested_amount: string;
  amount: string;
  destination_type: string;
  destination_id: string | null;
  mandatory: boolean;
  funded: boolean;
};

export type AllocationRun = {
  id: string;
  household_id: string;
  period_start: string;
  period_end: string;
  recognized_income: string;
  total_allocated: string;
  surplus: string;
  status: string;
  lines: AllocationLine[];
  unfunded_mandatory: { rule_id: string | null; name: string; requested_amount: string; amount: string }[];
};

export type AllocationRule = {
  id: string;
  household_id: string;
  name: string;
  type: string;
  basis: string;
  rate: string | null;
  amount: string | null;
  priority: number;
  mandatory: boolean;
  destination_type: string;
  destination_id: string | null;
  is_active: boolean;
};

export type SafeToSpendSnapshot = {
  currency: string;
  current: string;
  period: string;
  forecast: string;
  horizon_days: number;
  minimum_buffer_amount: string;
  components: {
    liquid_cash: string;
    expected_income: string;
    expected_contributions: string;
    committed_obligations: string;
    upcoming_bills: string;
    sinking_fund_requirements: string;
    protected_savings: string;
    protected_cash_held: string;
    remaining_mandatory_allocations: string;
    future_unfunded_obligations: string;
    horizon_unfunded_obligations: string;
    horizon_sinking_fund_requirements: string;
    horizon_upcoming_bills: string;
    pending_transactions: string;
  };
};

export type PurchaseCheckResult = {
  amount: string;
  affordable: boolean;
  severity: string;
  remaining_current_sts: string;
  obligations_affected: string[];
  buffer_breached: boolean;
  recommended_action: string;
};

export type HouseholdOverview = {
  household: Household;
  currency: string;
  cash_total: string;
  period_income: string;
  allocated_total?: string;
  surplus?: string;
  allocation?: AllocationRun | null;
  safe_to_spend?: SafeToSpendSnapshot;
  wealth?: {
    net_worth: string;
    investments: string;
    emergency_fund: string;
    debt: string;
  };
  health?: HealthScore | null;
  health_ready?: boolean;
  foundation?: {
    household: boolean;
    accounts: boolean;
    income: boolean;
    obligations: boolean;
    budget: boolean;
    goals: boolean;
    completed: number;
    total: number;
  };
  accounts: Account[];
  recent_transactions: Transaction[];
  upcoming_obligations?: CalendarEvent[];
};

export type HealthComponent = {
  key: string;
  weight: string;
  points: string;
  status?: "assessed" | "not_applicable" | "insufficient_data";
  reason?: string | null;
  inputs: Record<string, string | number | boolean | null>;
};

export type HealthScore = {
  score: string;
  label: string;
  period_start: string;
  period_end: string;
  components: HealthComponent[];
  assessment?: {
    score_status: "complete" | "provisional";
    applicable_weight: string;
    not_applicable_weight: string;
    insufficient_weight: string;
    assessment_coverage_pct: string;
    scoring_method: string;
  };
};

export type FinancialSnapshot = {
  id: string;
  period_start: string;
  period_end: string;
  income: string;
  expenses: string;
  savings: string;
  investments: string;
  giving: string;
  surplus: string;
  net_worth: string;
  health_score: string;
  payload: {
    shock?: string;
    health?: HealthScore;
  };
};

export type Report = {
  id: string;
  kind: string;
  period_start: string;
  period_end: string;
  payload: Record<string, unknown>;
};

export type Insights = {
  currency?: string;
  period_start: string;
  period_end: string;
  spend: { category: string; amount: string }[];
  top_categories: { category: string; amount: string }[];
  overspend: { category: string; amount: string }[];
  cash_flow: { period_start: string; period_label: string; income: string; expenses: string; surplus: string }[];
  net_worth: { period_start: string; period_label: string; net_worth: string }[];
  health_history: { period_start: string; period_label: string; score: string; label: string }[];
  giving: { allocated: string; actual: string; limit: string; vs_limit: string };
  patterns?: {
    code: string;
    severity: string;
    title: string;
    detail: string;
    evidence: Record<string, unknown>;
  }[];
  health: HealthScore;
};

export type Occurrence = {
  id: string;
  obligation_id: string;
  due_date: string;
  amount: string;
  funded_amount: string;
  coverage: string;
  coverage_label: string;
  status: string;
};

export type Obligation = {
  id: string;
  household_id: string;
  name: string;
  amount: string;
  currency: string;
  frequency: string;
  next_due_date: string;
  priority: string;
  sinking_fund: boolean;
  fund_id: string | null;
  fund_name: string | null;
  status: string;
  required_monthly: string;
  next_occurrence: Occurrence | null;
  occurrences: Occurrence[];
  beneficiary_name: string | null;
};

export type Fund = {
  id: string;
  household_id: string;
  name: string;
  target_amount: string;
  current_amount: string;
  target_date: string | null;
  obligation_id: string | null;
  obligation_name: string | null;
  monthly_contribution: string;
  required_monthly: string;
  expected_amount: string;
  shortfall: string;
  on_track: boolean;
  progress: string;
  coverage_label: string;
  account_id: string | null;
  is_protected: boolean;
  status: string;
};

export type BudgetCategory = {
  id: string;
  category_id: string;
  category_name: string;
  allocated_amount: string;
  spent_amount: string;
  remaining_amount: string;
  utilization: string | null;
  status: string;
  rollover: boolean;
};

export type Budget = {
  id: string;
  household_id: string;
  name: string;
  period_type: string;
  start_date: string;
  end_date: string;
  member_id: string | null;
  member_name: string | null;
  status: string;
  allocated_total: string;
  spent_total: string;
  remaining_total: string;
  categories: BudgetCategory[];
};

export type Recurring = {
  id: string;
  household_id: string;
  account_id: string;
  counterparty_account_id: string | null;
  member_id: string | null;
  category_id: string | null;
  amount: string;
  currency: string;
  type: string;
  frequency: string;
  next_date: string;
  merchant: string | null;
  description: string | null;
  is_active: boolean;
};

export type Alert = {
  id: string;
  household_id: string;
  type: string;
  severity: string;
  title: string;
  body: string;
  related_entity_type: string;
  related_entity_id: string;
  period_key: string;
  status: string;
};

let householdId: string | undefined;
let csrfToken: string | undefined;

export function setHouseholdId(id?: string) {
  householdId = id;
  currentHouseholdCache = undefined;
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("ipile:household-changed"));
  }
}

function readCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : undefined;
}

async function ensureCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken;
  const fromCookie = readCookie("ffos_csrf");
  if (fromCookie) {
    csrfToken = fromCookie;
    return fromCookie;
  }
  let response: Response;
  try {
    response = await fetch(`${requireApiUrl()}/api/v1/auth/csrf`, { credentials: "include" });
  } catch {
    throw new Error("We couldn't connect securely. Check your connection and try again.");
  }
  const raw = await response.text().catch(() => "");
  let data: { csrf_token?: string } = {};
  try {
    data = raw ? (JSON.parse(raw) as { csrf_token?: string }) : {};
  } catch {
    data = {};
  }
  if (!response.ok || !data.csrf_token) {
    throw new Error("We couldn't start a secure session. Please refresh the page and try again.");
  }
  csrfToken = data.csrf_token;
  return csrfToken;
}

export function clearCsrfToken() {
  csrfToken = undefined;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const apiUrl = requireApiUrl();
  const method = (init?.method ?? "GET").toUpperCase();
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(householdId ? { "X-Household-Id": householdId } : {}),
    ...((init?.headers as Record<string, string> | undefined) ?? {}),
  };
  const csrfExempt = [
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/csrf",
    "/api/v1/webhooks",
  ].some((prefix) => path === prefix || path.startsWith(`${prefix}/`));
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && !csrfExempt) {
    headers["X-CSRF-Token"] = await ensureCsrfToken();
  }

  let response: Response;
  try {
    response = await fetch(`${apiUrl}${path}`, {
      ...init,
      method,
      credentials: "include",
      headers,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new Error("Statement processing took too long. Try a smaller file or a CSV export.");
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error("Statement upload was cancelled.");
    }
    throw new Error("IPÌLẸ̀ is temporarily unavailable. Please try again in a moment.");
  }

  if (response.status === 403 && !csrfExempt && ["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    clearCsrfToken();
    headers["X-CSRF-Token"] = await ensureCsrfToken();
    const retry = await fetch(`${apiUrl}${path}`, {
      ...init,
      method,
      credentials: "include",
      headers,
    });
    return parseResponse<T>(retry);
  }

  return parseResponse<T>(response);
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  const rawText = await response.text().catch(() => "");
  let data: Record<string, unknown> = {};
  if (rawText) {
    try {
      const parsed: unknown = JSON.parse(rawText);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        data = parsed as Record<string, unknown>;
      }
    } catch {
      // A proxy, edge runtime, or unavailable backend may return HTML or an empty body.
      // Never expose that raw response to the user.
    }
  }

  if (!response.ok) {
    const retryAfter = response.headers.get("retry-after");
    const errorObject = data.error as { message?: unknown } | undefined;
    const detail = data.detail ?? errorObject?.message;
    const safeDetail = typeof detail === "string" && detail.length <= 240 ? detail : undefined;
    let message =
      response.status === 401
        ? "Your session may have expired. Please sign in again."
        : response.status === 403
          ? "You don't have permission to complete this action. Please refresh and try again."
          : response.status === 404
            ? "We couldn't find what you were looking for. Refresh the page and try again."
            : response.status === 409
              ? "This information is already in use. Check your details and try again."
              : response.status === 422
                ? "Some of the information needs attention. Check the fields and try again."
                : response.status === 429
                  ? "You're trying that a little too often. Please wait a moment and try again."
                  : response.status === 502
                    ? "I couldn't safely verify that answer against your household records. Please rephrase the question or try again."
                    : response.status >= 500
                      ? "IPÌLẸ̀ is temporarily unavailable. Please try again in a moment."
                      : safeDetail ?? "We couldn't complete that request. Please check your details and try again.";

    // Only surface concise, expected client-side validation messages.
    if (response.status >= 400 && response.status < 500 && safeDetail) {
      const friendlyDetails: Record<string, string> = {
        "Invalid credentials.": "Your email or password doesn't look right. Check your details and try again.",
        "Email already registered.": "An account with this email already exists. Sign in or use another email address.",
        "Account is disabled.": "This account is currently unavailable. Please contact support for help.",
        "Current password is incorrect.": "Your current password is incorrect. Please try again.",
      };
      message = friendlyDetails[safeDetail] ?? safeDetail;
    }
    if (retryAfter && response.status === 429) {
      message = `${message} Try again in ${retryAfter} seconds.`;
    }
    throw new Error(message);
  }

  if (!contentType.includes("application/json") || !rawText) {
    throw new Error("We couldn't complete that request because the service returned an unexpected response. Please try again.");
  }

  try {
    return JSON.parse(rawText) as T;
  } catch {
    throw new Error("We couldn't read the response from the service. Please try again.");
  }
}

export type MemberFinancialSummary = {
  currency: string;
  period_start: string;
  period_end: string;
  accessible_accounts: number;
  cash_total: string;
  income: string;
  expenses: string;
  net_cash_flow: string;
  transaction_count: number;
};

export function getMemberFinancialSummary(periodStart?: string, periodEnd?: string) {
  const params = new URLSearchParams();
  if (periodStart) params.set("period_start", periodStart);
  if (periodEnd) params.set("period_end", periodEnd);
  const query = params.toString() ? `?${params.toString()}` : "";
  return request<MemberFinancialSummary>(`/api/v1/member/financial-summary${query}`);
}

export function getOverview() {
  return request<HouseholdOverview>("/api/v1/overview");
}

let currentUserCache: { value: Promise<User>; expiresAt: number } | undefined;
let currentUserValue: User | undefined;
let currentHouseholdCache: { householdId: string | undefined; value: Promise<Household>; expiresAt: number } | undefined;

export function getCachedCurrentUser() {
  return currentUserValue;
}

export function getCurrentUser() {
  const now = Date.now();
  if (currentUserCache && currentUserCache.expiresAt > now) return currentUserCache.value;
  const value = request<User>("/api/v1/auth/me")
    .then((user) => {
      currentUserValue = user;
      return user;
    })
    .catch((error) => {
      currentUserCache = undefined;
      currentUserValue = undefined;
      throw error;
    });
  currentUserCache = { value, expiresAt: now + 15_000 };
  return value;
}

export function invalidateCurrentUserCache() {
  currentUserCache = undefined;
  currentUserValue = undefined;
}

export function getCurrentHousehold() {
  const now = Date.now();
  if (currentHouseholdCache && currentHouseholdCache.householdId === householdId && currentHouseholdCache.expiresAt > now) return currentHouseholdCache.value;
  const value = request<Household>("/api/v1/households/current").catch((error) => { currentHouseholdCache = undefined; throw error; });
  currentHouseholdCache = { householdId, value, expiresAt: now + 15_000 };
  return value;
}

export function getCurrencyCatalog() {
  return request<{ currencies: { code: string; name: string; symbol: string }[]; default: string }>("/api/v1/currencies");
}

export async function updateCurrentHousehold(body: {
  name?: string;
  minimum_buffer_amount?: string;
  fiscal_month_start_day?: number;
  reporting_currency?: string;
}) {
  const household = await request<Household>("/api/v1/households/current", {
    method: "PATCH",
    body: JSON.stringify(body),
  });
  currentHouseholdCache = undefined;
  if (typeof window !== "undefined") window.dispatchEvent(new Event("ipile:household-changed"));
  return household;
}

export function getFinancialHealth() {
  return request<HealthScore>("/api/v1/financial-health");
}

export function explainFinancialHealth() {
  return request<HealthScore>("/api/v1/financial-health/explain");
}

export function getInsights() {
  return request<Insights>("/api/v1/insights");
}

export function getSnapshots() {
  return request<FinancialSnapshot[]>("/api/v1/snapshots");
}

export function getMonthlyReport(period?: string) {
  const query = period ? `?period=${period}` : "";
  return request<Report>(`/api/v1/reports/monthly${query}`);
}

export function getQuarterlyReport(year?: number, quarter?: number) {
  const params = new URLSearchParams();
  if (year) params.set("year", String(year));
  if (quarter) params.set("quarter", String(quarter));
  const query = params.toString() ? `?${params}` : "";
  return request<Report>(`/api/v1/reports/quarterly${query}`);
}

export function getAnnualReport(year?: number) {
  const query = year ? `?year=${year}` : "";
  return request<Report>(`/api/v1/reports/annual${query}`);
}

export function getGivingReport(year?: number) {
  const query = year ? `?year=${year}` : "";
  return request<Report>(`/api/v1/reports/giving${query}`);
}

export type SimulationMonth = {
  month_index: number;
  income: string;
  contributions: string;
  debt_payments: string;
  debt_interest: string;
  expenses: string;
  debt_balance: string;
  surplus: string;
  cash: string;
  emergency: string;
  investments: string;
  net_worth: string;
  forecast_sts: string;
  cash_flow: string;
  obligations: string;
  emergency_fund: string;
  investments_status: string;
  safe_to_spend: string;
  net_worth_delta: string;
};

export type SimulationRun = {
  id: string;
  name: string;
  status: string;
  parameters: Record<string, unknown>;
  months: SimulationMonth[];
  baseline_months: SimulationMonth[];
  summary: SimulationMonth;
  baseline_summary: SimulationMonth;
};

export function runSimulation(body: {
  name?: string;
  monthly_income?: string;
  income_change_rate?: string;
  contribution_change_rate?: string;
  annual_income_growth_rate?: string;
  annual_expense_inflation_rate?: string;
  annual_investment_return_rate?: string;
  debt_strategy?: "snowball" | "avalanche";
  debt_extra_payment?: string;
  expense_category_deltas?: Record<string, string>;
  obligation_deltas?: Record<string, string>;
  investment_override?: string;
  unexpected_expense?: string;
  unexpected_expense_month?: number;
  horizon_months?: number;
}) {
  return request<SimulationRun>("/api/v1/simulations", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getSimulation(id: string) {
  return request<SimulationRun>(`/api/v1/simulations/${id}`);
}

export type Notification = {
  id: string;
  household_id: string;
  alert_id: string | null;
  channel: string;
  title: string;
  body: string;
  severity: string;
  status: string;
  created_at: string;
  read_at: string | null;
};

export type AutomationTick = {
  id: string;
  household_id: string;
  tick_type: string;
  period_key: string;
  status: string;
  result: Record<string, unknown>;
  skipped: boolean;
};

export function getNotifications(unreadOnly = false) {
  const query = unreadOnly ? "?unread_only=true" : "";
  return request<Notification[]>(`/api/v1/notifications${query}`);
}

export function markNotificationRead(id: string) {
  return request<Notification>(`/api/v1/notifications/${id}/read`, { method: "POST" });
}

export function runAutomationTick(body: { tick_type?: string; period_key?: string } = {}) {
  return request<AutomationTick>("/api/v1/automation/tick", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export type AiExplain = {
  explanation: string;
  source: string;
  payload: Record<string, unknown>;
};

export function explainWithAi() {
  return request<AiExplain>("/api/v1/ai/explain", { method: "POST" });
}

export type AssistantHistoryTurn = {
  role: "user" | "assistant";
  content: string;
};

export type AssistantToolTrace = {
  tool_name: string;
  status: "success" | "rejected";
};

export type AssistantMessageResponse = {
  answer: string;
  provider: string;
  model: string;
  tool_calls: AssistantToolTrace[];
  read_only: true;
  turns: number;
};

export type AssistantToolCatalog = {
  tools: { name: string; description: string; parameters?: Record<string, unknown> }[];
  execution_policy: "allowlisted_read_only";
};

export function postAssistantMessage(message: string, history: AssistantHistoryTurn[] = []) {
  return request<AssistantMessageResponse>("/api/v1/assistant/message", {
    method: "POST",
    body: JSON.stringify({ message, history: history.slice(-12) }),
  });
}

export function getAssistantTools() {
  return request<AssistantToolCatalog>("/api/v1/assistant/tools");
}

export type StatementExtractionReview = {
  extraction_method: string;
  status: "verified" | "incomplete" | "needs_review" | "manually_accepted";
  confidence: number;
  requires_manual_review: boolean;
  row_count: number;
  summary: {
    opening_balance: string | null;
    closing_balance: string | null;
    total_debits: string | null;
    total_credits: string | null;
    debit_count: number | null;
    credit_count: number | null;
    currency: string | null;
    period_start: string | null;
    period_end: string | null;
  };
  validation: {
    status: string;
    debit_total: string;
    credit_total: string;
    debit_count: number;
    credit_count: number;
    balance_check_count: number;
  };
  issues: {
    code: string;
    message: string;
    severity: string;
    page: number | null;
    row: number | null;
    field: string | null;
  }[];
  metadata: {
    institution: string | null;
    currency: string | null;
    page_count: number;
    transaction_pages: number[];
  };
  manual_review?: { acknowledged: boolean; reason: string; reviewed_at: string };
};

export type ImportJob = {
  id: string;
  household_id: string;
  source: string;
  filename: string | null;
  status: string;
  created_count: number;
  skipped_count: number;
  error_count: number;
  result: {
    sender?: string;
    subject?: string;
    received_at?: string | null;
    processed_at?: string;
    intent?: string;
    rejection?: { category: string; reason: string };
    provider?: string;
    message_id?: string | null;
    suggested_account_id?: string | null;
    account_match?: string;
    corrected?: boolean;
    intelligence?: {
      confidence_score: number;
      confidence_band: "high" | "medium" | "low";
      review_reasons: string[];
      account_match: string;
      suggested_account_id: string | null;
      sender_verified: boolean;
      category_suggestion: { name: string | null; confidence: string; reason: string };
      normalized_event: {
        provider: string;
        provider_event_id: string | null;
        external_id: string;
        occurred_on: string;
        amount: string;
        currency: string | null;
        direction: string;
        description: string | null;
        merchant: string | null;
        sender_verified: boolean;
      };
    };
    errors?: string[];
    extraction_method?: string;
    processing_stage?: string;
    error?: string;
    extraction_status?: string;
    account_section?: string | null;
    available_sections?: string[];
    section_count?: number;
    extraction_issues?: { code: string; message: string; severity: string }[];
    extraction?: StatementExtractionReview;
    account_id?: string;
    row_count?: number;
    duplicate_count_at_preview?: number;
    rows?: {
      date: string;
      amount: string;
      currency?: string | null;
      type: string;
      description: string | null;
      external_id?: string;
      merchant?: string | null;
      category_name?: string | null;
      value_date?: string | null;
      transaction_datetime?: string | null;
      running_balance?: string | null;
      source_page?: number | null;
      extraction_confidence?: number | null;
    }[];
  };
};

export function previewImport(body: { account_id: string; source: "csv" | "statement"; content: string; filename?: string }) {
  return request<ImportJob>("/api/v1/imports/preview", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function previewStatementUpload(
  accountId: string,
  file: File,
  accountSection?: string,
): Promise<ImportJob> {
  const body = new FormData();
  body.append("account_id", accountId);
  body.append("file", file);
  if (accountSection) body.append("account_section", accountSection);

  // Return as soon as the backend durably queues the upload. The page owns
  // progress polling so the user sees the queued state immediately.
  return request<ImportJob>("/api/v1/imports/preview-upload", {
    method: "POST",
    body,
  });
}

export function getStatementImportJob(jobId: string) {
  return request<ImportJob>(`/api/v1/imports/jobs/${jobId}`);
}

export function confirmStatementReview(jobId: string, reason: string) {
  return request<ImportJob>(`/api/v1/imports/jobs/${jobId}/review-confirmation`, {
    method: "POST",
    body: JSON.stringify({ acknowledge_discrepancies: true, reason }),
  });
}

export function commitStagedImport(jobId: string, accountId: string) {
  return request<ImportJob>(`/api/v1/imports/jobs/${jobId}/commit`, {
    method: "POST",
    body: JSON.stringify({ account_id: accountId }),
  });
}

export function createImportMailbox() {
  return request<{ address: string; enabled: boolean; note: string }>("/api/v1/imports/mailbox", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function getImportReview() {
  return request<ImportJob[]>("/api/v1/imports/review");
}

export function approveEmailImport(jobId: string, accountId: string) {
  return request<ImportJob>(`/api/v1/imports/${jobId}/approve`, {
    method: "POST",
    body: JSON.stringify({ account_id: accountId }),
  });
}

export function rejectEmailImport(jobId: string, reason = "Rejected by household reviewer.") {
  return request<ImportJob>(`/api/v1/imports/${jobId}/reject`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function correctEmailImport(
  jobId: string,
  correction: { amount?: string; date?: string; type?: "income" | "expense"; description?: string; currency?: string },
) {
  return request<ImportJob>(`/api/v1/imports/${jobId}/review`, {
    method: "PATCH",
    body: JSON.stringify(correction),
  });
}

export type GmailSyncSummary = {
  scanned: number;
  queued: number;
  auto_posted: number;
  rejected: number;
  ignored: number;
  duplicate: number;
  last_checked_at: string;
};
export type GmailConnectionStatus = {
  connected: boolean;
  email_address: string | null;
  last_sync_at: string | null;
  last_error: string | null;
  last_sync_summary: GmailSyncSummary | null;
  review_queue: { pending_review: number; rejected: number };
};
export const getGmailConnection = () => request<GmailConnectionStatus>("/api/v1/imports/gmail/connection");
export const connectGmail = () => request<{ authorization_url: string }>("/api/v1/imports/gmail/connect", { method: "POST" });
export const disconnectGmail = () => request<{ connected: boolean }>("/api/v1/imports/gmail/disconnect", { method: "POST" });
export const syncGmail = () => request<GmailSyncSummary>("/api/v1/imports/gmail/sync", { method: "POST" });
export type GmailDiagnostics = {
  totals: { all: number; pending_review: number; rejected: number; ignored: number; approved: number; recoverable_rejected: number };
  rejections_by_category: Record<string, number>;
  messages_by_sender_domain: Record<string, number>;
};
export type GmailReprocessItem = {
  import_job_id: string; sender: string | null; subject: string | null; outcome: string;
  reason: string | null; amount: string | null; currency: string | null; direction: string | null; date: string | null;
};
export type GmailReprocessPreview = {
  dry_run: boolean; scanned: number; outcomes: Record<string, number>; items: GmailReprocessItem[];
};
export const getGmailDiagnostics = () => request<GmailDiagnostics>("/api/v1/imports/gmail/diagnostics");
export const getGmailProviders = () => request<{ configured_sender_domains: string[]; required_provider_domains: string[]; missing_provider_domains: string[] }>("/api/v1/imports/gmail/providers");
export const previewGmailReprocessing = (payload: { limit?: number; received_from?: string; received_to?: string }) =>
  request<GmailReprocessPreview>("/api/v1/imports/gmail/reprocess/preview", { method: "POST", body: JSON.stringify(payload) });
export const reprocessGmailRejections = (payload: { limit?: number; received_from?: string; received_to?: string }) =>
  request<{ dry_run: boolean; scanned: number; recovered?: number; still_rejected?: number; duplicates?: number }>("/api/v1/imports/gmail/reprocess", {
    method: "POST", body: JSON.stringify({ ...payload, confirm: true }),
  });
export type ImportAutomationMode = "review_everything" | "auto_trusted" | "full_automation";
export const getImportPreferences = () => request<{ automation_mode: ImportAutomationMode }>("/api/v1/imports/preferences");
export const updateImportPreferences = (automation_mode: ImportAutomationMode) =>
  request<{ automation_mode: ImportAutomationMode }>("/api/v1/imports/preferences", {
    method: "PUT",
    body: JSON.stringify({ automation_mode }),
  });

export function exportHousehold() {
  return request<Record<string, unknown>>("/api/v1/export");
}

export function deleteCurrentHousehold() {
  return request<void>("/api/v1/households/current", { method: "DELETE" });
}

export type Invite = {
  id: string;
  household_id: string;
  email: string;
  role: string;
  token: string | null;
  invitation_url?: string | null;
  status: string;
  expires_at: string;
};

export function listInvites() {
  return request<Invite[]>("/api/v1/invites");
}

export function createInvite(body: { email: string; role: string }) {
  return request<Invite>("/api/v1/invites", { method: "POST", body: JSON.stringify(body) });
}

export function revokeInvite(id: string) {
  return request<void>(`/api/v1/invites/${id}`, { method: "DELETE" });
}

export function resendInvite(id: string) {
  return request<Invite>(`/api/v1/invites/${id}/resend`, { method: "POST" });
}

export function previewInvite(token: string) {
  return request<{
    id: string;
    household_id: string;
    household_name: string;
    email: string;
    role: string;
    status: string;
    expires_at: string;
  }>(`/api/v1/invites/preview/${encodeURIComponent(token)}`);
}

export function acceptInvite(token: string) {
  return request<{ id: string; household_id: string; role: string }>("/api/v1/invites/accept", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export type Billing = {
  household_id: string;
  plan: string;
  plan_name: string;
  price_monthly: string;
  currency: string;
  billing_status: string;
  plans: { id: string; name: string; price_monthly: string; currency: string; description: string }[];
};

export function getBilling() {
  return request<Billing>("/api/v1/billing");
}

export function changeBillingPlan(plan: string) {
  return request<Billing>("/api/v1/billing/plan", {
    method: "POST",
    body: JSON.stringify({ plan }),
  });
}

export type SupportTicket = {
  id: string;
  household_id: string | null;
  subject: string;
  body: string;
  status: string;
  created_at: string;
};

export function listSupportTickets() {
  return request<SupportTicket[]>("/api/v1/support/tickets");
}

export function createSupportTicket(body: { subject: string; body: string }) {
  return request<SupportTicket>("/api/v1/support/tickets", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function onboardHousehold(body: { name: string; minimum_buffer_amount?: string; base_currency?: string; country?: string }) {
  return request<Household>("/api/v1/onboarding/household", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getAccounts() {
  return request<Account[]>("/api/v1/accounts");
}

export function getSafeToSpend() {
  return request<SafeToSpendSnapshot>("/api/v1/safe-to-spend");
}

export function getCashFlowForecast(horizonDays: 7 | 30 | 60 | 90 | 180 | 365 = 90) {
  return request<CashFlowForecast>(`/api/v1/cash-flow/forecast?horizon_days=${horizonDays}`);
}


export function getForecastIntelligence(horizonDays: 7 | 30 | 60 | 90 | 180 | 365 = 90) {
  return request<ForecastIntelligence>(`/api/v1/cash-flow/forecast/intelligence?horizon_days=${horizonDays}`);
}

export function runPurchaseCheck(body: { amount: string; category_id?: string; account_id?: string }) {
  return request<PurchaseCheckResult>("/api/v1/purchase-checks", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getAllocationRules() {
  return request<AllocationRule[]>("/api/v1/allocation-rules");
}

export function createAllocationRule(body: {
  name: string;
  type: string;
  basis?: string;
  rate?: string | null;
  amount?: string | null;
  priority?: number;
  mandatory?: boolean;
  destination_type: string;
  destination_id?: string | null;
}) {
  return request<AllocationRule>("/api/v1/allocation-rules", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getLatestAllocation() {
  return request<AllocationRun>("/api/v1/allocations/latest");
}

export function runAllocation() {
  return request<AllocationRun>("/api/v1/allocations/run", { method: "POST" });
}

export type WealthSnapshot = {
  currency: string;
  net_worth: string;
  total_assets: string;
  total_liabilities: string;
  emergency_fund: string;
  investments: string;
  debt: string;
  buckets: {
    cash: string;
    savings: string;
    investments: string;
    business: string;
    property: string;
    vehicle: string;
    other: string;
    loans: string;
    credit: string;
    other_debt: string;
  };
  history: {
    period_start: string;
    period_end: string;
    as_of: string;
    net_worth: string;
    total_assets: string;
    total_liabilities: string;
  }[];
};

export type HouseholdAsset = {
  id: string;
  name: string;
  type: string;
  current_value: string;
  is_emergency: boolean;
  include_in_net_worth: boolean;
};

export type HouseholdLiability = {
  id: string;
  name: string;
  type: string;
  current_balance: string;
  interest_rate?: string | null;
  minimum_payment?: string | null;
  status: string;
};

export type DebtStrategy = {
  strategy: string;
  order: {
    id: string;
    name: string;
    balance: string;
    interest_rate: string;
    min_payment: string;
    position: number;
  }[];
  months: number;
  total_interest: string;
  total_paid: string;
  paid_off: boolean;
  remaining_balance: string;
  schedule_summary: {
    month: number;
    total_payment: string;
    total_interest: string;
    remaining_balance: string;
    debts_remaining: number;
  }[];
};

export type DebtStrategies = {
  extra_payment: string;
  currency: string;
  snowball: DebtStrategy;
  avalanche: DebtStrategy;
  liabilities_considered: number;
};

export type HouseholdInvestment = {
  id: string;
  name: string;
  type: string;
  current_value: string;
  cost_basis: string;
  institution: string | null;
};

export function getNetWorth() {
  return request<WealthSnapshot>("/api/v1/net-worth");
}

export function getAssets() {
  return request<HouseholdAsset[]>("/api/v1/assets");
}

export function createAsset(body: {
  name: string;
  type: string;
  current_value: string;
  account_id?: string;
  is_emergency?: boolean;
}) {
  return request<HouseholdAsset>("/api/v1/assets", { method: "POST", body: JSON.stringify(body) });
}

export function getLiabilities() {
  return request<HouseholdLiability[]>("/api/v1/liabilities");
}

export function getDebtStrategies(extraPayment = "0") {
  return request<DebtStrategies>(`/api/v1/debts/strategies?extra_payment=${encodeURIComponent(extraPayment)}`);
}

export function createLiability(body: {
  name: string;
  type: string;
  current_balance: string;
  interest_rate?: string;
  minimum_payment?: string;
}) {
  return request<HouseholdLiability>("/api/v1/liabilities", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function payLiability(id: string, body: { account_id: string; amount: string }) {
  return request<HouseholdLiability>(`/api/v1/liabilities/${id}/payments`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export type WealthPerformance = {
  currency: string; as_of: string; current_value: string; remaining_cost_basis: string;
  invested_capital: string; unrealized_gain: string; realized_gain: string;
  dividend_income: string; total_return: string; return_percent: string | null;
  allocation: { type: string; value: string; weight_percent: string }[];
  household_allocation: { type: string; value: string; weight_percent: string }[];
  wealth_insights: { severity: string; code: string; title: string; explanation: string }[];
  holdings: { id: string; name: string; type: string; institution: string | null; current_value: string; cost_basis: string; unrealized_gain: string; last_valued_at: string | null; valuation_history: { as_of: string; current_value: string; cost_basis: string; source: string }[] }[];
  net_worth_history: { period_start: string; as_of: string; portfolio_value: string }[];
  performance_method: string; read_only: true;
};
export const getWealthPerformance = () => request<WealthPerformance>("/api/v1/wealth/performance");
export const recordInvestmentValuation = (id: string, body: { current_value: string; as_of: string; note?: string }) =>
  request<{ investment_id: string; as_of: string; current_value: string; cost_basis: string; source: string; note: string | null }>(
    "/api/v1/investments/" + id + "/valuation", { method: "POST", body: JSON.stringify(body) }
  );

export function getInvestments() {
  return request<HouseholdInvestment[]>("/api/v1/investments");
}

export function getCashFlow(periodStart?: string, periodEnd?: string) {
  const params = new URLSearchParams();
  if (periodStart) params.set("period_start", periodStart);
  if (periodEnd) params.set("period_end", periodEnd);
  const query = params.toString() ? `?${params.toString()}` : "";
  return request<CashFlow>(`/api/v1/cash-flow${query}`);
}

export function createInvestment(body: {
  name: string;
  type?: string;
  current_value?: string;
  cost_basis?: string;
  institution?: string;
  account_id?: string;
}) {
  return request<HouseholdInvestment>("/api/v1/investments", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export type HouseholdGoal = {
  id: string;
  household_id: string;
  name: string;
  type: string;
  target_amount: string;
  current_amount: string;
  remaining: string;
  deadline: string | null;
  monthly_contribution: string | null;
  required_monthly: string;
  months_left: number | null;
  priority: number;
  progress: string;
  percent: number;
  coverage_label: string;
  status: string;
};

export function getGoals() {
  return request<HouseholdGoal[]>("/api/v1/goals");
}

export function createGoal(body: {
  name: string;
  type: string;
  target_amount: string;
  current_amount?: string;
  deadline?: string;
  monthly_contribution?: string;
}) {
  return request<HouseholdGoal>("/api/v1/goals", { method: "POST", body: JSON.stringify(body) });
}

export type BusinessPnL = {
  revenue: string;
  expenses: string;
  profit: string;
  family_invested: string;
  family_withdrawn: string;
  current_business_equity: string;
  family_return: string;
};

export type BusinessEmployee = {
  id: string;
  business_id: string;
  name: string;
  role: string;
  compensation: string | null;
  status: string;
};

export type BusinessTx = {
  id: string;
  type: string;
  amount: string;
  date: string;
  description: string | null;
};

export type HouseholdBusiness = {
  id: string;
  household_id: string;
  name: string;
  type: string;
  account_id: string | null;
  status: string;
  pnl: BusinessPnL;
  employees: BusinessEmployee[];
  transactions: BusinessTx[];
};

export function getBusinesses() {
  return request<HouseholdBusiness[]>("/api/v1/businesses");
}

export function createBusiness(body: { name: string; type?: string }) {
  return request<HouseholdBusiness>("/api/v1/businesses", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getBusiness(id: string) {
  return request<HouseholdBusiness>(`/api/v1/businesses/${id}`);
}

export function getBusinessPnL(id: string) {
  return request<BusinessPnL>(`/api/v1/businesses/${id}/pnl`);
}

export function addBusinessEmployee(id: string, body: { name: string; role?: string }) {
  return request<BusinessEmployee>(`/api/v1/businesses/${id}/employees`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function postBusinessTx(
  id: string,
  body: { type: string; amount: string; date: string; account_id?: string; description?: string },
) {
  return request<HouseholdBusiness>(`/api/v1/businesses/${id}/transactions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export type BusinessCashFlow = {
  business_id: string;
  business_name: string;
  period_start: string;
  period_end: string;
  currency: string;
  operating_inflows: string;
  operating_outflows: string;
  operating_net_cash_flow: string;
  capital_contributions: string;
  owner_withdrawals: string;
  financing_net_cash_flow: string;
  net_cash_flow: string;
  current_business_cash: string | null;
  transaction_count: number;
  cash_balance_note: string;
};

export type BusinessPortfolioReport = {
  household_id: string;
  period_start: string;
  period_end: string;
  currency: string;
  businesses: BusinessCashFlow[];
  totals: {
    operating_inflows: string;
    operating_outflows: string;
    operating_net_cash_flow: string;
    capital_contributions: string;
    owner_withdrawals: string;
    financing_net_cash_flow: string;
    net_cash_flow: string;
    current_business_cash: string;
    business_count: number;
    currency: string;
  };
  separation: {
    household_income_and_expenses_included: boolean;
    business_cash_included_in_household_safe_to_spend: boolean;
    capital_contributions_are_operating_expenses: boolean;
    note: string;
  };
};

export function getBusinessPortfolioReport(periodStart?: string, periodEnd?: string) {
  const query = new URLSearchParams();
  if (periodStart) query.set("period_start", periodStart);
  if (periodEnd) query.set("period_end", periodEnd);
  const queryString = query.toString();
  const suffix = queryString ? `?${queryString}` : "";
  return request<BusinessPortfolioReport>(`/api/v1/businesses/reports/consolidated${suffix}`);
}

export function getBusinessCashFlow(id: string, periodStart?: string, periodEnd?: string) {
  const query = new URLSearchParams();
  if (periodStart) query.set("period_start", periodStart);
  if (periodEnd) query.set("period_end", periodEnd);
  const queryString = query.toString();
  const suffix = queryString ? `?${queryString}` : "";
  return request<BusinessCashFlow>(`/api/v1/businesses/${id}/cash-flow${suffix}`);
}

export function contributeToGoal(id: string, body: { account_id: string; amount: string }) {
  return request<HouseholdGoal>(`/api/v1/goals/${id}/contributions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function recordInvestmentTx(
  id: string,
  body: { type: string; amount: string; date: string; account_id?: string },
) {
  return request<{ id: string }>(`/api/v1/investments/${id}/transactions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export const api = {
  health: () => request<{ status: string }>("/api/v1/health"),
  me: () => getCurrentUser(),
  register: (body: {
    email: string;
    password: string;
    display_name: string;
    invite_token?: string;
    create_household?: boolean;
  }) =>
    request<User>("/api/v1/auth/register", { method: "POST", body: JSON.stringify(body) }).then(
      (user) => {
        invalidateCurrentUserCache();
        clearCsrfToken();
        return user;
      },
    ),
  login: (body: { email: string; password: string }) =>
    request<User>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(body) }).then(
      (user) => {
        invalidateCurrentUserCache();
        clearCsrfToken();
        return user;
      },
    ),
  logout: () =>
    request<void>("/api/v1/auth/logout", { method: "POST" }).then(() => {
      invalidateCurrentUserCache();
      clearCsrfToken();
    }),
  changePassword: (body: { current_password: string; new_password: string }) =>
    request<void>("/api/v1/auth/password/change", { method: "POST", body: JSON.stringify(body) }),
  getOverview,
  getMemberFinancialSummary,
  getFinancialHealth,
  explainFinancialHealth,
  getInsights,
  getSnapshots,
  getMonthlyReport,
  getQuarterlyReport,
  getAnnualReport,
  getGivingReport,
  runSimulation,
  getSimulation,
  getNotifications,
  markNotificationRead,
  runAutomationTick,
  explainWithAi,
  postAssistantMessage,
  getAssistantTools,
  getSafeToSpend,
  runPurchaseCheck,
  getAllocationRules,
  getLatestAllocation,
  runAllocation,
  getAccounts,
  getNetWorth,
  getAssets,
  createAsset,
  getLiabilities,
  createLiability,
  payLiability,
  getInvestments,
  createInvestment,
  recordInvestmentTx,
  getGoals,
  createGoal,
  contributeToGoal,
  getBusinesses,
  createBusiness,
  getBusiness,
  getBusinessPnL,
  getBusinessPortfolioReport,
  getBusinessCashFlow,
  addBusinessEmployee,
  postBusinessTx,
  households: () => request<HouseholdMembership[]>("/api/v1/households"),
  currentHousehold: () => request<Household>("/api/v1/households/current"),
  members: () => request<Member[]>("/api/v1/members"),
  createMember: (body: {
    display_name: string;
    role: string;
    relationship: string;
    member_type: string;
  }) => request<Member>("/api/v1/members", { method: "POST", body: JSON.stringify(body) }),
  updateMember: (id: string, body: {
    display_name?: string;
    role?: string;
    relationship?: string;
    member_type?: string;
    permissions?: { view_all_contributions?: boolean; view_all_obligations?: boolean };
  }) =>
    request<Member>(`/api/v1/members/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteMember: (id: string) => request<void>(`/api/v1/members/${id}`, { method: "DELETE" }),
  transferOwnership: (member_id: string) =>
    request<HouseholdMembership>("/api/v1/households/current/transfer-ownership", {
      method: "POST",
      body: JSON.stringify({ member_id }),
    }),
  accounts: () => request<Account[]>("/api/v1/accounts"),
  createAccount: (body: {
    name: string;
    type: string;
    currency?: string;
    institution?: string;
    current_balance?: string;
    is_protected?: boolean;
    access_scope?: "shared" | "personal";
    owner_member_id?: string;
  }) => request<Account>("/api/v1/accounts", { method: "POST", body: JSON.stringify(body) }),
  currentMember: async () => {
    // Older production API deployments do not expose GET /members/me yet.
    // Resolve the current household member using endpoints already supported
    // by those deployments, while preserving household scoping.
    const [user, members] = await Promise.all([
      getCurrentUser(),
      request<Member[]>("/api/v1/members"),
    ]);
    const member = members.find((row) => row.user_id === user.id);
    if (!member) {
      throw new Error("Your household member profile could not be found.");
    }
    return member;
  },
  deleteAccount: (id: string) => request<void>(`/api/v1/accounts/${id}`, { method: "DELETE" }),
  deleteUnusedAccount: (id: string) => request<void>(`/api/v1/accounts/${id}/delete-unused`, { method: "POST" }),
  updateAccount: (id: string, body: {
    name?: string;
    institution?: string | null;
    is_protected?: boolean;
    is_emergency?: boolean;
    include_in_safe_to_spend?: boolean;
    include_in_net_worth?: boolean;
    status?: string;
  }) => request<Account>(`/api/v1/accounts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  categories: () => request<Category[]>("/api/v1/categories"),
  billing: () => request<BillingSnapshot>("/api/v1/billing"),
  startBillingCheckout: () =>
    request<BillingCheckout>("/api/v1/billing/checkout", { method: "POST" }),
  verifyBillingPayment: (reference: string) =>
    request<BillingCheckout>(`/api/v1/billing/verify/${encodeURIComponent(reference)}`),
  cancelBillingSubscription: () =>
    request<BillingSnapshot>("/api/v1/billing/cancel", { method: "POST" }),
  incomeSources: () => request<IncomeSource[]>("/api/v1/income/sources"),
  incomeSourceSummary: () => request<IncomeSourceSummary>("/api/v1/income/sources/summary"),
  createIncomeSource: (
    body: { name: string; expected_amount: string; type?: string },
    idempotencyKey: string,
  ) =>
    request<IncomeSource>("/api/v1/income/sources", {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  deleteIncomeSource: (id: string) =>
    request<void>(`/api/v1/income/sources/${id}`, { method: "DELETE" }),
  income: () => request<Transaction[]>("/api/v1/income"),
  deleteIncome: (id: string) =>
    request<void>(`/api/v1/income/${id}`, { method: "DELETE" }),
  recordIncome: (
    body: {
      account_id: string;
      amount: string;
      date: string;
      income_source_id?: string;
      description?: string;
    },
    idempotencyKey: string,
  ) =>
    request<Transaction>("/api/v1/income", {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  transactions: (query = "") => request<Transaction[]>(`/api/v1/transactions${query}`),
  createTransaction: (body: {
    account_id: string;
    amount: string;
    type: string;
    date: string;
    counterparty_account_id?: string;
    category_id?: string;
    member_id?: string;
    access_scope?: "shared" | "personal";
    description?: string;
    merchant?: string;
  }, idempotencyKey: string) =>
    request<Transaction>("/api/v1/transactions", {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  updateTransaction: (
    id: string,
    body: { merchant?: string | null; description?: string | null; category_id?: string | null; date?: string; member_id?: string | null },
  ) => request<Transaction>(`/api/v1/transactions/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteTransaction: (id: string) => request<void>(`/api/v1/transactions/${id}`, { method: "DELETE" }),
  voidTransaction: (id: string) =>
    request<Transaction>(`/api/v1/transactions/${id}/void`, { method: "POST" }),
  budgets: () => request<Budget[]>("/api/v1/budget"),
  createBudget: (body: {
    name: string;
    period_type?: string;
    start_date?: string;
    end_date?: string;
    member_id?: string;
    categories: { category_id: string; allocated_amount: string }[];
  }) => request<Budget>("/api/v1/budget", { method: "POST", body: JSON.stringify(body) }),
  recurring: () => request<Recurring[]>("/api/v1/recurring"),
  createRecurring: (body: {
    account_id: string;
    amount: string;
    type: string;
    frequency: string;
    next_date: string;
    category_id?: string;
    member_id?: string;
    counterparty_account_id?: string;
    description?: string;
    merchant?: string;
  }) => request<Recurring>("/api/v1/recurring", { method: "POST", body: JSON.stringify(body) }),
  postRecurring: (id: string) => request<Transaction>(`/api/v1/recurring/${id}/post`, { method: "POST" }),
  deleteRecurring: (id: string) => request<void>(`/api/v1/recurring/${id}`, { method: "DELETE" }),
  alerts: () => request<Alert[]>("/api/v1/alerts"),
  readAlert: (id: string) => request<Alert>(`/api/v1/alerts/${id}/read`, { method: "POST" }),
  obligations: () => request<Obligation[]>("/api/v1/obligations"),
  createObligation: (body: {
    name: string;
    amount: string;
    frequency: string;
    next_due_date: string;
    priority?: string;
    sinking_fund?: boolean;
    beneficiary_name?: string;
  }) => request<Obligation>("/api/v1/obligations", { method: "POST", body: JSON.stringify(body) }),
  payOccurrence: (obligationId: string, occurrenceId: string, accountId: string) =>
    request<Obligation>(`/api/v1/obligations/${obligationId}/occurrences/${occurrenceId}/pay`, {
      method: "POST",
      body: JSON.stringify({ account_id: accountId }),
    }),
  funds: () => request<Fund[]>("/api/v1/funds"),
  createFund: (body: {
    name: string;
    target_amount: string;
    target_date?: string;
    obligation_id?: string;
    monthly_contribution?: string;
  }) => request<Fund>("/api/v1/funds", { method: "POST", body: JSON.stringify(body) }),
  contribute: (fundId: string, body: { account_id: string; amount: string }) =>
    request<Fund>(`/api/v1/funds/${fundId}/contributions`, { method: "POST", body: JSON.stringify(body) }),
  calendar: (days = 30) => request<CalendarEvent[]>(`/api/v1/calendar?days=${days}`),
  getCashFlow: (periodStart?: string, periodEnd?: string) => {
    const params = new URLSearchParams();
    if (periodStart) params.set("period_start", periodStart);
    if (periodEnd) params.set("period_end", periodEnd);
    const query = params.toString() ? `?${params.toString()}` : "";
    return request<CashFlow>(`/api/v1/cash-flow${query}`);
  },
  getCashFlowForecast: (horizonDays: 7 | 30 | 60 | 90 | 180 | 365 = 90) =>
    request<CashFlowForecast>(`/api/v1/cash-flow/forecast?horizon_days=${horizonDays}`),
  givingSummary: () => request<GivingSummary>("/api/v1/giving/summary"),
  givingPolicies: () => request<GivingPolicy[]>("/api/v1/giving/policies"),
  createGivingPolicy: (body: {
    name: string;
    kind: string;
    monthly_limit?: string;
    annual_limit?: string;
    requires_dual_approval?: boolean;
  }) => request<GivingPolicy>("/api/v1/giving/policies", { method: "POST", body: JSON.stringify(body) }),
  createGiving: (body: {
    kind: string;
    amount: string;
    account_id: string;
    policy_id?: string;
    beneficiary?: string;
    notes?: string;
    date?: string;
  }) => request<GivingRecord>("/api/v1/giving", { method: "POST", body: JSON.stringify(body) }),
  approveGiving: (id: string) =>
    request<GivingRecord>(`/api/v1/giving/${id}/approve`, { method: "POST" }),
  rejectGiving: (id: string) =>
    request<GivingRecord>(`/api/v1/giving/${id}/reject`, { method: "POST" }),
};


export type ContributionAgreement = {
  id: string;
  household_id: string;
  member_id: string;
  name: string;
  amount: string;
  currency: string;
  cadence: string;
  due_day: number | null;
  start_date: string;
  end_date: string | null;
  status: string;
  notes: string | null;
};

export type ContributionRecord = {
  id: string;
  household_id: string;
  agreement_id: string;
  member_id: string;
  amount: string;
  currency: string;
  contributed_on: string;
  transaction_id: string | null;
  note: string | null;
};

export type ContributionForecast = {
  currency: string;
  horizon_days: number;
  expected: string;
  verified_received: string;
  outstanding: string;
  other_currency_outstanding: Record<string, string>;
  rows: ContributionScheduleRow[];
};

export type ContributionScheduleRow = {
  agreement_id: string;
  member_id: string;
  name: string;
  due_date: string;
  currency: string;
  expected_amount: string;
  paid_amount: string;
  outstanding_amount: string;
  status: "paid" | "partial" | "overdue" | "upcoming";
};

export function getContributionForecast(horizonDays = 90) {
  return request<ContributionForecast>(
    `/api/v1/contributions/forecast?horizon_days=${horizonDays}`,
  );
}

export function listContributionSchedule(fromDate?: string, toDate?: string) {
  const params = new URLSearchParams();
  if (fromDate) params.set("from_date", fromDate);
  if (toDate) params.set("to_date", toDate);
  const query = params.toString() ? `?${params.toString()}` : "";
  return request<ContributionScheduleRow[]>(`/api/v1/contributions/schedule${query}`);
}

export function listContributionAgreements() {
  return request<ContributionAgreement[]>("/api/v1/contributions");
}

export function updateContributionAgreement(
  id: string,
  body: {
    amount?: string;
    cadence?: string;
    due_day?: number | null;
    end_date?: string | null;
    status?: string;
    notes?: string | null;
  },
) {
  return request<ContributionAgreement>(`/api/v1/contributions/${id}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function createContributionAgreement(body: {
  member_id: string;
  name: string;
  amount: string;
  currency: string;
  cadence: string;
  due_day?: number;
  start_date: string;
  end_date?: string;
  notes?: string;
}) {
  return request<ContributionAgreement>("/api/v1/contributions", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function listContributionRecords(id: string) {
  return request<ContributionRecord[]>(`/api/v1/contributions/${id}/records`);
}

export function recordContribution(id: string, body: {
  amount: string;
  contributed_on: string;
  transaction_id?: string;
  note?: string;
}) {
  return request<ContributionRecord>(`/api/v1/contributions/${id}/records`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}


export type ReceiptDocument = {
  id: string;
  account_id: string;
  document_type: "receipt" | "invoice";
  document_reference: string | null;
  due_date: string | null;
  obligation_id: string | null;
  filename: string | null;
  media_type: string;
  status: string;
  merchant: string | null;
  date: string | null;
  amount: string | null;
  currency: string | null;
  extracted: {
    overall_confidence?: number;
    field_confidence?: Record<string, number>;
    warnings?: string[];
  };
  transaction_id: string | null;
  created_at: string | null;
};

export function getReceipts() {
  return request<ReceiptDocument[]>("/api/v1/receipts");
}

export function previewReceipt(accountId: string, file: File, documentType: "auto" | "receipt" | "invoice" = "auto") {
  const body = new FormData();
  body.set("account_id", accountId);
  body.set("file", file);
  body.set("document_type", documentType);
  return request<ReceiptDocument>("/api/v1/receipts/preview", { method: "POST", body });
}

export function correctReceipt(id: string, body: {
  amount?: string;
  date?: string;
  merchant?: string | null;
  currency?: string;
  document_reference?: string | null;
  due_date?: string | null;
}) {
  return request<ReceiptDocument>(`/api/v1/receipts/${id}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function approveReceipt(id: string) {
  return request<ReceiptDocument>(`/api/v1/receipts/${id}/approve`, { method: "POST" });
}

export function recordInvoicePayable(id: string) {
  return request<ReceiptDocument>(`/api/v1/receipts/${id}/record-payable`, { method: "POST" });
}

export function rejectReceipt(id: string) {
  return request<ReceiptDocument>(`/api/v1/receipts/${id}/reject`, { method: "POST" });
}

export type BankConnection = {
  id: string; account_id: string; provider: string; institution_name: string | null;
  masked_account_number: string | null; currency: string | null; status: string;
  data_status: string; provider_balance: string | null; provider_balance_as_of: string | null;
  last_synced_at: string | null; last_error: string | null; created_at: string | null;
};
export type BankSyncRun = {
  id: string; connection_id: string; reconciliation_session_id: string | null;
  retry_of_id: string | null; trigger_type: string; status: string; attempt: number;
  fetched_count: number; staged_count: number; duplicate_count: number; rejected_count: number;
  error_code: string | null; error_message: string | null; started_at: string | null; completed_at: string | null;
};
export type ReconciliationItem = { id: string; date: string; amount: string; currency: string; type: string; merchant: string | null; description: string | null; status: string; match_reason: string | null; suggested_transaction: Transaction | null };
export type ReconciliationSession = { id: string; account_id: string; source: string; status: string; total_rows: number; matched_count: number; suggested_count: number; unmatched_count: number; conflict_count: number; balance_difference: string | null; items?: ReconciliationItem[] };
export const getBankConnections = () => request<BankConnection[]>("/api/v1/bank-connections");
export const initiateBankConnection = (id: string) => request<{connection: BankConnection; mono_url:string}>("/api/v1/bank-connections/initiate?account_id="+encodeURIComponent(id),{method:"POST"});
export const syncBankConnection = (id: string) => request<{session_id:string; sync_run: BankSyncRun}>("/api/v1/bank-connections/"+id+"/sync",{method:"POST"});
export const getBankSyncRuns = (id: string) => request<BankSyncRun[]>("/api/v1/bank-connections/"+id+"/sync-runs");
export const retryBankSync = (id: string, runId: string) => request<{session_id:string; sync_run: BankSyncRun}>("/api/v1/bank-connections/"+id+"/sync-runs/"+runId+"/retry",{method:"POST"});
export const disconnectBankConnection = (id: string) => request<BankConnection>("/api/v1/bank-connections/"+id+"/disconnect",{method:"POST"});
export const reauthorizeBankConnection = (id: string) => request<{mono_url:string}>("/api/v1/bank-connections/"+id+"/reauthorize",{method:"POST"});
export const getReconciliationSessions = () => request<ReconciliationSession[]>("/api/v1/reconciliation/sessions");
export const getReconciliationSession = (id: string) => request<ReconciliationSession>("/api/v1/reconciliation/sessions/"+id);
export function previewReconciliationStatement(accountId: string,file: File) { const body=new FormData(); body.set("account_id",accountId); body.set("file",file); return request<ReconciliationSession>("/api/v1/reconciliation/sessions/preview",{method:"POST",body}); }
export const matchReconciliationItem = (id: string,transactionId: string) => request<ReconciliationItem>("/api/v1/reconciliation/items/"+id+"/match",{method:"POST",body:JSON.stringify({transaction_id:transactionId})});
export const postReconciliationItem = (id: string) => request<ReconciliationItem>("/api/v1/reconciliation/items/"+id+"/post",{method:"POST"});
export const ignoreReconciliationItem = (id: string) => request<ReconciliationItem>("/api/v1/reconciliation/items/"+id+"/ignore",{method:"POST"});
export const completeReconciliationSession = (id: string) => request<ReconciliationSession>("/api/v1/reconciliation/sessions/"+id+"/complete",{method:"POST"});

export type ReconciliationCandidate = Pick<Transaction, "id" | "date" | "amount" | "currency" | "type" | "merchant" | "description">;
export const getReconciliationCandidates = (id: string) =>
  request<ReconciliationCandidate[]>("/api/v1/reconciliation/items/" + id + "/candidates");
