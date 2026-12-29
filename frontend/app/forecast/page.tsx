"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PurchaseCheckModal } from "@/components/allocation/PurchaseCheckModal";
import { SafeToSpend } from "@/components/financial/SafeToSpend";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { SectionHeader } from "@/components/layouts/SectionHeader";
import { AppShell } from "@/components/shared/AppShell";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { Button } from "@/components/ui/button";
import { getSafeToSpend, getCashFlowForecast, getForecastIntelligence, type CashFlowForecast, type ForecastIntelligence, type SafeToSpendSnapshot } from "@/lib/api";

export default function ForecastPage() {
  const [data, setData] = useState<SafeToSpendSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checkOpen, setCheckOpen] = useState(false);
  const [timeline, setTimeline] = useState<CashFlowForecast | null>(null);
  const [timelineError, setTimelineError] = useState<string | null>(null);
  const [timelineLoading, setTimelineLoading] = useState(true);
  const [horizonDays, setHorizonDays] = useState<7 | 30 | 90 | 180 | 365>(90);
  const [intelligence, setIntelligence] = useState<ForecastIntelligence | null>(null);
  const [intelligenceError, setIntelligenceError] = useState<string | null>(null);
  const [intelligenceLoading, setIntelligenceLoading] = useState(true);

  useEffect(() => {
    const openCheck =
      typeof window !== "undefined" && new URLSearchParams(window.location.search).get("check") === "1";
    getSafeToSpend()
      .then((snap) => {
        setData(snap);
        if (openCheck) setCheckOpen(true);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    let active = true;
    setTimelineLoading(true);
    setTimeline(null);
    setTimelineError(null);
    getCashFlowForecast(horizonDays)
      .then((result) => {
        if (active) setTimeline(result);
      })
      .catch((err: Error) => {
        if (active) setTimelineError(err.message);
      })
      .finally(() => {
        if (active) setTimelineLoading(false);
      });
    return () => {
      active = false;
    };
  }, [horizonDays]);

  useEffect(() => {\n    let active = true;\n    setIntelligenceLoading(true);\n    setIntelligence(null);\n    setIntelligenceError(null);\n    getForecastIntelligence(horizonDays)\n      .then((result) => { if (active) setIntelligence(result); })\n      .catch((err: Error) => { if (active) setIntelligenceError(err.message); })\n      .finally(() => { if (active) setIntelligenceLoading(false); });\n    return () => { active = false; };\n  }, [horizonDays]);\n\n  return (
    <AppShell>
      {!data && !error ? <LoadingState /> : null}
      {error ? (
        <ContentContainer>
          <ErrorState message={error} />
        </ContentContainer>
      ) : null}
      {data ? (
        <ContentContainer>
          <PageHeader
            eyebrow="Intelligence"
            title="Forecast"
            description="What can we safely spend ahead?"
            actions={
              <Button type="button" variant="outline" size="sm" asChild>
                <Link href="/overview">Back to Home</Link>
              </Button>
            }
          />
          <SafeToSpend
            snapshot={{ ...data, current: data.forecast }}
            currency={data.currency}
            label="Safe-to-Spend engine forecast · 90 days"
            description="The existing deterministic 90-day Safe-to-Spend calculation. The dated cash-flow timeline below has its own selectable horizon."
            onInspect={() => setCheckOpen(true)}
          />
          <p className="text-sm text-muted">
            Showing forecast Safe to Spend over {data.horizon_days} days. Current STS remains{" "}
            <MoneyAmount amount={data.current} currency={data.currency} />.
          </p>
          <section className="grid gap-3 md:grid-cols-3">
            <Metric label="Current" amount={data.current} currency={data.currency} />
            <Metric label="Period" amount={data.period} currency={data.currency} />
            <Metric label="Minimum buffer" amount={data.minimum_buffer_amount} currency={data.currency} />
          </section>

          <section className="mt-8 space-y-4">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <SectionHeader title="Cash-flow timeline" description="A dated view of recorded recurring income, contributions, bills and obligations. This forecast is read-only." />
                {timeline ? <p className="text-xs text-muted">As of {timeline.as_of} · Through {timeline.horizon_end} · {timeline.event_count} dated events</p> : null}
              </div>
              <div className="flex flex-wrap gap-1" aria-label="Forecast horizon">
                {([7, 30, 90, 180, 365] as const).map((days) => (
                  <button
                    key={days}
                    type="button"
                    aria-pressed={horizonDays === days}
                    onClick={() => setHorizonDays(days)}
                    className={`border px-3 py-2 text-xs ${horizonDays === days ? "border-ink bg-ink text-white" : "border-line bg-surface text-muted"}`}
                  >
                    {days} days
                  </button>
                ))}
              </div>
            </div>
            {timelineLoading ? <LoadingState /> : null}
            {timelineError ? <ErrorState message={timelineError} /> : null}
            {timeline ? (
              <>
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  <Metric label="Opening cash" amount={timeline.opening_cash} currency={timeline.currency} />
                  <Metric label="Projected closing liquid cash" amount={timeline.projected_closing_cash} currency={timeline.currency} />
                  <Metric label="Closing spendable after buffer" amount={timeline.projected_closing_after_minimum_buffer} currency={timeline.currency} />
                  <Metric label="Lowest spendable after buffer" amount={timeline.lowest_projected_after_minimum_buffer} currency={timeline.currency} />
                </div>
                {timeline.minimum_buffer_breached ? (
                  <div className="border border-warning/40 bg-warning/5 px-4 py-3 text-sm">
                    <strong>Minimum buffer at risk.</strong> The projected Safe-to-Spend falls below the household minimum buffer during this horizon.
                  </div>
                ) : null}
                {timeline.funding_shortfall ? (
                  <div className="border border-danger/40 bg-danger/5 px-4 py-3 text-sm">
                    <strong>Projected funding shortfall.</strong> The dated forecast falls below zero at least once. This is a warning, not a payment instruction.
                  </div>
                ) : null}

                <section className="space-y-4 border border-line bg-surface p-4" aria-labelledby="forecast-intelligence-heading">
                  <div>
                    <h3 id="forecast-intelligence-heading" className="font-semibold">Forecast intelligence</h3>
                    <p className="mt-1 text-sm text-muted">Deterministic findings from the complete dated forecast, with linked evidence. Recommendations are suggestions only; IPÌLẸ̀ does not execute financial actions.</p>
                  </div>
                  {intelligenceLoading ? <p className="text-sm text-muted">Assessing forecast evidence…</p> : null}
                  {intelligenceError ? <p role="alert" className="text-sm text-danger">Forecast intelligence is unavailable: {intelligenceError}</p> : null}
                  {intelligence ? (
                    <>
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="border border-line px-2 py-1">Coverage: {intelligence.coverage.status}</span>
                        <span className="border border-line px-2 py-1">As of {intelligence.as_of}</span>
                        <span className="border border-line px-2 py-1">{intelligence.summary.event_count} dated events analysed</span>
                      </div>
                      <p className="text-sm">{intelligence.summary.summary_text}</p>
                      {intelligence.risks.length ? (
                        <div className="grid gap-3 lg:grid-cols-2">
                          {intelligence.risks.map((risk) => (
                            <article key={risk.risk_ref} className="border border-line p-3">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <h4 className="font-medium">{risk.title}</h4>
                                <span className="border border-line px-2 py-1 text-xs uppercase">{risk.severity}</span>
                              </div>
                              <p className="mt-2 text-sm text-muted">{risk.explanation_text}</p>
                              <p className="mt-2 text-xs text-muted">Confidence: {risk.confidence} · {risk.start_date ?? "Date not identified"}{risk.end_date && risk.end_date !== risk.start_date ? ` – ${risk.end_date}` : ""}</p>
                              {risk.affected_amount !== null ? <p className="mt-2 text-sm font-medium">Affected amount: <MoneyAmount amount={risk.affected_amount} currency={risk.currency} /></p> : null}
                              <div className="mt-3 space-y-1 border-t border-line pt-2">
                                <p className="text-xs font-medium">Evidence</p>
                                {risk.evidence_refs.map((ref) => {
                                  const item = intelligence.evidence.find((entry) => entry.evidence_ref === ref);
                                  return item ? <p key={ref} className="text-xs text-muted">{item.measure.replaceAll("_", " ")}: {item.value} {item.currency} · {item.effective_date ?? "Horizon-level projection"} · {ref}</p> : <p key={ref} className="text-xs text-warning">Evidence reference unavailable: {ref}</p>;
                                })}
                              </div>
                            </article>
                          ))}
                        </div>
                      ) : <p className="border border-line p-3 text-sm">No configured deterministic risk rule was triggered. This is not a guarantee that no financial risk exists; review the coverage limitations below.</p>}
                      {intelligence.recommendations.length ? (
                        <div>
                          <h4 className="font-medium">What to consider</h4>
                          <ul className="mt-2 space-y-2">
                            {intelligence.recommendations.map((item) => (
                              <li key={item.recommendation_ref} className="border border-line p-3">
                                <p className="text-sm">{item.recommendation_text}</p>
                                <p className="mt-1 text-xs text-muted">{item.rationale_text}</p>
                                <p className="mt-1 text-xs text-muted">Linked risk: {item.triggered_by_risk_ref} · Decision required · Not executed</p>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                      <div className="border-t border-line pt-3">
                        <h4 className="font-medium">Coverage and exclusions</h4>
                        {intelligence.coverage.coverage_note ? <p className="mt-1 text-sm text-muted">{intelligence.coverage.coverage_note}</p> : null}
                        {intelligence.coverage.limitations.length || intelligence.coverage.overlap_warnings.length || Object.keys(intelligence.coverage.excluded_foreign_currency_contributions).length ? (
                          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">
                            {intelligence.coverage.limitations.map((item) => <li key={item}>{item.replaceAll("_", " ")}</li>)}
                            {intelligence.coverage.overlap_warnings.map((item) => <li key={item}>Potential overlap: {item}</li>)}
                            {Object.entries(intelligence.coverage.excluded_foreign_currency_contributions).map(([currency, amount]) => <li key={currency}>Excluded outstanding contribution: {currency} {amount}</li>)}
                          </ul>
                        ) : <p className="mt-1 text-sm text-muted">No coverage limitations were reported by the forecast engine.</p>}
                      </div>
                      <p className="text-xs text-muted">Read-only analysis · No financial records changed · Projected values are not guaranteed outcomes.</p>
                    </>
                  ) : null}
                </section>
                <div className="grid gap-3 lg:grid-cols-2">
                  <div className="border border-line bg-surface p-4">
                    <h3 className="font-medium">Monthly forecast</h3>
                    <div className="mt-3 overflow-x-auto">
                      <table className="min-w-full text-left text-xs">
                        <thead className="border-b border-line text-muted">
                          <tr><th className="py-2 pr-3">Month</th><th className="py-2 pr-3">Inflows</th><th className="py-2 pr-3">Outflows</th><th className="py-2 pr-3">Closing cash</th><th className="py-2 pr-3">Closing Safe-to-Spend</th><th className="py-2">After buffer</th></tr>
                        </thead>
                        <tbody>
                          {timeline.monthly.map((month) => (
                            <tr key={month.month} className="border-b border-line last:border-0">
                              <td className="py-2 pr-3 whitespace-nowrap">{month.month}</td>
                              <td className="py-2 pr-3"><MoneyAmount amount={month.inflows} currency={timeline.currency} /></td>
                              <td className="py-2 pr-3"><MoneyAmount amount={month.outflows} currency={timeline.currency} /></td>
                              <td className="py-2 pr-3"><MoneyAmount amount={month.closing_cash} currency={timeline.currency} /></td><td className="py-2 pr-3"><MoneyAmount amount={month.closing_safe_to_spend} currency={timeline.currency} /></td><td className="py-2"><MoneyAmount amount={month.closing_after_minimum_buffer} currency={timeline.currency} /></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    {timeline.event_count === 0 ? <p className="mt-3 text-sm text-muted">No dated forecast events were found in this horizon. Monthly balances remain flat; undated assumptions are shown separately.</p> : null}
                  </div>
                  <div className="border border-line bg-surface p-4">
                    <h3 className="font-medium">Forecast assumptions and coverage</h3>\n                    <p className="mt-2 text-xs text-muted">{timeline.cash_basis}</p>
                    <dl className="mt-3 space-y-2 text-sm">
                      <div className="flex justify-between gap-3"><dt className="text-muted">Protected cash held</dt><dd><MoneyAmount amount={timeline.safe_to_spend_context.protected_cash_held ?? "0.00"} currency={timeline.currency} /></dd></div>
                      <div className="flex justify-between gap-3"><dt className="text-muted">Protected savings excluded from liquid cash</dt><dd><MoneyAmount amount={timeline.safe_to_spend_context.protected_savings ?? "0.00"} currency={timeline.currency} /></dd></div>
                      <div className="flex justify-between gap-3"><dt className="text-muted">Minimum buffer</dt><dd><MoneyAmount amount={timeline.safe_to_spend_context.minimum_buffer ?? "0.00"} currency={timeline.currency} /></dd></div>
                      <div className="flex justify-between gap-3"><dt className="text-muted">Pending transactions</dt><dd><MoneyAmount amount={timeline.safe_to_spend_context.pending_transactions ?? "0.00"} currency={timeline.currency} /></dd></div>
                      <div className="flex justify-between gap-3"><dt className="text-muted">Expected income remaining in current period (undated)</dt><dd><MoneyAmount amount={timeline.safe_to_spend_context.undated_expected_income_remaining_current_period ?? "0.00"} currency={timeline.currency} /></dd></div>
                      <div className="flex justify-between gap-3"><dt className="text-muted">Mandatory allocations remaining in current period (undated)</dt><dd><MoneyAmount amount={timeline.safe_to_spend_context.undated_mandatory_allocations_current_period ?? "0.00"} currency={timeline.currency} /></dd></div>
                      <div className="flex justify-between gap-3"><dt className="text-muted">Sinking-fund requirements in current period (undated)</dt><dd><MoneyAmount amount={timeline.safe_to_spend_context.undated_sinking_fund_requirements_current_period ?? "0.00"} currency={timeline.currency} /></dd></div>
                    </dl>
                    <p className="mt-3 text-xs leading-5 text-muted">{String(timeline.coverage.coverage_note ?? "")}</p>
                    <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-muted">
                      {timeline.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                    </ul>
                  </div>
                </div>
                <div className="border border-line bg-surface p-4">
                  <h3 className="font-medium">Dated cash-flow events</h3>
                  {timeline.timeline_truncated ? <p className="mt-2 text-xs text-muted">Showing the first 500 dated events. Monthly totals and closing projections include all returned forecast events.</p> : null}
                  {timeline.timeline.length ? (
                    <div className="mt-3 overflow-x-auto">
                      <table className="min-w-full text-left text-sm">
                        <thead className="border-b border-line bg-subtle text-muted">
                          <tr><th className="px-3 py-2">Date</th><th className="px-3 py-2">Event</th><th className="px-3 py-2">Amount</th><th className="px-3 py-2">Projected cash</th><th className="px-3 py-2">Safe-to-Spend</th><th className="px-3 py-2">After buffer</th></tr>
                        </thead>
                        <tbody>
                          {timeline.timeline.map((event, index) => (
                            <tr key={`${event.date}-${event.kind}-${index}`} className="border-b border-line last:border-0">
                              <td className="px-3 py-2 whitespace-nowrap">{event.date}</td>
                              <td className="px-3 py-2"><span className="font-medium">{event.description}</span><span className="block text-xs text-muted">{event.kind.replaceAll("_", " ")}</span></td>
                              <td className="px-3 py-2 whitespace-nowrap"><MoneyAmount amount={event.cash_delta} currency={timeline.currency} /></td>
                              <td className="px-3 py-2 whitespace-nowrap"><MoneyAmount amount={event.projected_cash_after_event} currency={timeline.currency} /></td>
                              <td className="px-3 py-2 whitespace-nowrap"><MoneyAmount amount={event.projected_safe_to_spend_after_event} currency={timeline.currency} /></td><td className="px-3 py-2 whitespace-nowrap"><MoneyAmount amount={event.projected_spendable_after_buffer} currency={timeline.currency} /></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : <p className="mt-3 text-sm text-muted">No dated income, expenses, contributions or obligations were returned for this period. Undated income assumptions are not assigned dates.</p>}
                </div>
              </>
            ) : null}
          </section>

                    <SectionHeader title="How your forecast is calculated" description="The money coming in and the commitments that need to be covered." />
          <div className="grid gap-2 md:grid-cols-2">
            {(
              [
                ["liquid_cash", "Liquid cash"],
                ["expected_income", "Expected income"],
                ["expected_contributions", "Expected contributions (forecast only)"],
                ["committed_obligations", "Committed obligations"],
                ["upcoming_bills", "Upcoming bills"],
                ["sinking_fund_requirements", "Sinking fund requirements"],
                ["protected_savings", "Protected savings"],
                ["pending_transactions", "Pending transactions"],
              ] as const
            ).map(([key, label]) => (
              <div
                key={key}
                className="flex items-baseline justify-between border border-line bg-surface px-4 py-3 text-sm"
              >
                <span className="text-muted">{label}</span>
                <MoneyAmount amount={data.components[key]} currency={data.currency} />
              </div>
            ))}
          </div>
          {checkOpen ? (
            <PurchaseCheckModal
              currency={data.currency}
              snapshot={data}
              onClose={() => setCheckOpen(false)}
            />
          ) : null}
        </ContentContainer>
      ) : null}
    </AppShell>
  );
}

function Metric({
  label,
  amount,
  currency,
}: {
  label: string;
  amount: string;
  currency: string;
}) {
  return (
    <div className="border border-line bg-surface px-4 py-4">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className="mt-2 text-2xl tabular">
        <MoneyAmount amount={amount} currency={currency} />
      </p>
    </div>
  );
}
