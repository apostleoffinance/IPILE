"use client";

import { useEffect, useState } from "react";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { AppShell } from "@/components/shared/AppShell";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { getBusinessPortfolioReport, type BusinessPortfolioReport } from "@/lib/api";
import { useHouseholdCurrency } from "@/hooks/useHouseholdCurrency";

function localDate(value: Date) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function currentMonthStart() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-01`;
}

function today() {
  return localDate(new Date());
}

export default function BusinessReportsPage() {
  const [report, setReport] = useState<BusinessPortfolioReport | null>(null);
  const [start, setStart] = useState(currentMonthStart);
  const [end, setEnd] = useState(today);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const currency = useHouseholdCurrency() ?? "NGN";

  async function load() {
    setLoading(true);
    setError(null);
    try {
      setReport(await getBusinessPortfolioReport(start, end));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load consolidated business reporting.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <AppShell>
      <ContentContainer>
        <div className="ipile-business-page space-y-6">
          <PageHeader
            eyebrow="Business"
            title="Business performance"
            description="Consolidated cash-flow reporting across your household's businesses. Business books remain separate from household spending."
            actions={<a className="text-sm underline" href="/business">Business workspace</a>}
          />
          <section className="flex flex-wrap items-end gap-3 rounded-xl border border-line bg-surface p-4">
            <label className="grid gap-1 text-sm">
              <span className="text-muted">From</span>
              <input className="rounded-md border border-line bg-background px-3 py-2" type="date" value={start} max={end} onChange={(event) => setStart(event.target.value)} />
            </label>
            <label className="grid gap-1 text-sm">
              <span className="text-muted">To</span>
              <input className="rounded-md border border-line bg-background px-3 py-2" type="date" value={end} min={start} onChange={(event) => setEnd(event.target.value)} />
            </label>
            <button className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-white disabled:opacity-50" disabled={!start || !end || start > end || loading} onClick={() => void load()}>
              {loading ? "Refreshing…" : "Apply period"}
            </button>
          </section>
          {error ? <ErrorState message={error} /> : null}
          {loading && !report ? <LoadingState /> : null}
          {report && report.businesses.length === 0 ? (
            <EmptyState title="No businesses yet" body="Create a business first. Its transactions will appear here without being mixed into household income or Safe to Spend." actionLabel="Open businesses" actionHref="/business" />
          ) : null}
          {report && report.businesses.length > 0 ? (
            <>
              <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <Metric label="Operating inflows" amount={report.totals.operating_inflows} currency={currency} />
                <Metric label="Operating outflows" amount={report.totals.operating_outflows} currency={currency} />
                <Metric label="Operating net cash flow" amount={report.totals.operating_net_cash_flow} currency={currency} />
                <Metric label="Current business cash" amount={report.totals.current_business_cash} currency={currency} />
              </section>
              <section className="space-y-3">
                <h2 className="text-lg font-semibold">Business breakdown</h2>
                {report.businesses.map((business) => (
                  <article key={business.business_id} className="rounded-xl border border-line bg-surface p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="font-semibold">{business.business_name}</h3>
                        <p className="text-xs text-muted">{business.transaction_count} recorded transactions · {business.period_start} to {business.period_end}</p>
                      </div>
                      <p className="text-lg font-semibold"><MoneyAmount amount={business.net_cash_flow} currency={currency} /></p>
                    </div>
                    <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      <Metric label="Revenue" amount={business.operating_inflows} currency={currency} />
                      <Metric label="Expenses + payroll" amount={business.operating_outflows} currency={currency} />
                      <Metric label="Capital contributed" amount={business.capital_contributions} currency={currency} />
                      <Metric label="Owner withdrawals" amount={business.owner_withdrawals} currency={currency} />
                    </div>
                    <p className="mt-3 text-xs text-muted">{business.cash_balance_note}</p>
                  </article>
                ))}
              </section>
              <p className="rounded-lg border border-line p-4 text-sm text-muted">{report.separation.note}</p>
            </>
          ) : null}
        </div>
      </ContentContainer>
    </AppShell>
  );
}

function Metric({ label, amount, currency }: { label: string; amount: string; currency: string }) {
  return (
    <div className="rounded-lg border border-line bg-background p-3">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className="mt-2 text-lg font-semibold"><MoneyAmount amount={amount} currency={currency} /></p>
    </div>
  );
}
