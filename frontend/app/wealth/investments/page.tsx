"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { InvestmentSummaryCard } from "@/components/financial/Summaries";
import { NetWorthChart } from "@/components/charts/NetWorthChart";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { SectionHeader } from "@/components/layouts/SectionHeader";
import { AppShell } from "@/components/shared/AppShell";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import {
  createInvestment,
  getAccounts,
  getInvestments,
  getWealthPerformance,
  recordInvestmentValuation,
  recordInvestmentTx,
  type Account,
  type HouseholdInvestment,
  type WealthPerformance,
} from "@/lib/api";

export default function InvestmentsPage() {
  const [rows, setRows] = useState<HouseholdInvestment[]>([]);
  const [performance, setPerformance] = useState<WealthPerformance | null>(null);
  const [valuationId, setValuationId] = useState("");
  const [valuationValue, setValuationValue] = useState("");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [name, setName] = useState("");
  const [type, setType] = useState("equity");
  const [value, setValue] = useState("");
  const [buyId, setBuyId] = useState("");
  const [buyAmount, setBuyAmount] = useState("");
  const [accountId, setAccountId] = useState("");
  const [pending, setPending] = useState(false);

  async function refresh() {
    const [nextRows, nextAccounts, nextPerformance] = await Promise.all([getInvestments(), getAccounts(), getWealthPerformance()]);
    setRows(nextRows);
    setAccounts(nextAccounts);
    setPerformance(nextPerformance);
    if (!accountId && nextAccounts[0]) setAccountId(nextAccounts[0].id);
    if (!buyId && nextRows[0]) setBuyId(nextRows[0].id);
    if (!valuationId && nextRows[0]) setValuationId(nextRows[0].id);
    setLoaded(true);
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, []);

  async function onCreate(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await createInvestment({ name, type, current_value: value || "0.00" });
      setName("");
      setValue("");
      setType("equity");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add investment.");
    } finally {
      setPending(false);
    }
  }

  async function onBuy(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await recordInvestmentTx(buyId, {
        type: "buy",
        amount: buyAmount,
        date: new Date().toISOString().slice(0, 10),
        account_id: accountId || undefined,
      });
      setBuyAmount("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record buy.");
    } finally {
      setPending(false);
    }
  }

  const totalValue = useMemo(
    () => rows.reduce((sum, row) => sum + Number(row.current_value), 0).toFixed(2),
    [rows],
  );

  async function onValuation(event: FormEvent) {
    event.preventDefault();
    if (!valuationId || !valuationValue) return;
    setPending(true);
    setError(null);
    try {
      await recordInvestmentValuation(valuationId, {
        current_value: valuationValue,
        as_of: new Date().toISOString().slice(0, 10),
        note: "Manually updated market valuation",
      });
      setValuationValue("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update valuation.");
    } finally {
      setPending(false);
    }
  }

  return (
    <AppShell>
      <ContentContainer>
        <div className="ipile-wealth-page ipile-wealth-investments">
        <PageHeader eyebrow="Wealth" title="Investments" description="Are we getting richer through holdings?" />
        {error ? <ErrorState message={error} /> : null}
        {!loaded && !error ? <LoadingState /> : null}
        {loaded ? <InvestmentSummaryCard totalValue={totalValue} count={rows.length} /> : null}
        {performance ? (
          <section className="space-y-4 rounded-xl border border-line bg-surface p-4">
            <SectionHeader title="Portfolio performance" />
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {[
                ["Current value", performance.current_value],
                ["Cost basis", performance.remaining_cost_basis],
                ["Unrealised gain/loss", performance.unrealized_gain],
                ["Total return", performance.total_return],
              ].map(([label, amount]) => <div key={label} className="rounded-lg bg-background p-3"><p className="text-xs text-muted">{label}</p><p className="mt-1 text-lg font-semibold tabular-nums">{amount} {performance.currency}</p></div>)}
            </div>
            <div className="flex flex-wrap gap-4 text-sm text-muted">
              <span>Realised gain: {performance.realized_gain}</span><span>Dividends: {performance.dividend_income}</span><span>Return: {performance.return_percent === null ? "Not yet measurable" : `${performance.return_percent}%`}</span>
            </div>
            {performance.wealth_insights.length ? <div className="space-y-2">{performance.wealth_insights.map((insight) => <article key={insight.code} className="rounded-lg border border-line p-3"><p className="text-sm font-medium">{insight.title}</p><p className="mt-1 text-xs text-muted">{insight.explanation}</p></article>)}</div> : null}
            {performance.household_allocation.length ? <div className="space-y-2"><p className="text-sm font-medium">Household asset allocation</p>{performance.household_allocation.map((row) => <div key={row.type} className="flex items-center justify-between text-xs"><span className="capitalize">{row.type}</span><span className="tabular-nums">{row.value} · {row.weight_percent}%</span></div>)}</div> : null}
            {performance.allocation.length ? <div className="space-y-2"><p className="text-sm font-medium">Investment allocation by asset class</p>{performance.allocation.map((row) => <div key={row.type} className="grid grid-cols-[100px_1fr_80px] items-center gap-2 text-xs"><span className="capitalize">{row.type}</span><div className="h-2 overflow-hidden rounded-full bg-muted/30"><div className="h-full rounded-full bg-accent" style={{ width: `${Math.min(100, Math.max(0, Number(row.weight_percent)))}%` }} /></div><span className="text-right tabular-nums">{row.weight_percent}%</span></div>)}</div> : null}
            {performance.net_worth_history.length ? (
              <div className="space-y-2">
                <p className="text-sm font-medium">Portfolio value history</p>
                <NetWorthChart points={performance.net_worth_history.map((row) => ({
                  label: row.period_start.slice(0, 7),
                  net_worth: row.portfolio_value,
                }))} />
              </div>
            ) : null}
            <div className="space-y-2">
              <p className="text-sm font-medium">Valuation history by holding</p>
              {performance.holdings.map((holding) => (
                <details key={holding.id} className="rounded-lg border border-line p-3">
                  <summary className="cursor-pointer text-sm font-medium">
                    {holding.name} · last valued {holding.last_valued_at || "not recorded"}
                  </summary>
                  <div className="mt-2 space-y-1 text-xs text-muted">
                    {holding.valuation_history.map((point) => (
                      <p key={point.as_of}>{point.as_of} · {point.current_value} {performance.currency} · {point.source}</p>
                    ))}
                  </div>
                </details>
              ))}
            </div>
            <p className="text-xs text-muted">{performance.performance_method}</p>
          </section>
        ) : null}
        <SectionHeader title="Holdings" />
        {!rows.length && loaded ? (
          <EmptyState title="No investments yet" body="Add a holding to track cost basis and current value." />
        ) : (
          <div className="space-y-2">
            {rows.map((row) => (
              <div
                key={row.id}
                className="ipile-wealth-row flex items-baseline justify-between border border-line bg-surface px-4 py-3"
              >
                <div>
                  <p className="text-sm">{row.name}</p>
                  <p className="mt-1 text-xs capitalize text-muted">
                    {row.type}
                    {row.institution ? ` · ${row.institution}` : ""}
                    {` · cost ${row.cost_basis}`}
                  </p>
                </div>
                <MoneyAmount amount={row.current_value} />
              </div>
            ))}
          </div>
        )}
        <form onSubmit={onCreate} className="ipile-wealth-form grid gap-3 rounded-md border border-line bg-surface p-5 md:grid-cols-4">
          <Input
            placeholder="Holding name"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <Select
            value={type}
            onChange={(event) => setType(event.target.value)}
          >
            <option value="equity">Equity</option>
            <option value="fund">Fund</option>
            <option value="bond">Bond</option>
            <option value="treasury">Treasury</option>
            <option value="crypto">Crypto</option>
            <option value="other">Other</option>
          </Select>
          <Input
            placeholder="Current value"
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
          <Button type="submit" disabled={pending}>
            Add investment
          </Button>
        </form>
        {rows.length ? (
          <form onSubmit={onValuation} className="ipile-wealth-form grid gap-3 rounded-md border border-line bg-surface p-5 md:grid-cols-3">
            <label className="text-sm">Holding
              <Select className="mt-1" value={valuationId} onChange={(event) => setValuationId(event.target.value)}>
                {rows.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
              </Select>
            </label>
            <label className="text-sm">Latest market value
              <Input className="mt-1" placeholder="Current market value" value={valuationValue} onChange={(event) => setValuationValue(event.target.value)} />
            </label>
            <div className="flex items-end"><Button type="submit" disabled={pending || !valuationValue}>Update valuation</Button></div>
          </form>
        ) : null}
        {rows.length ? (
          <form onSubmit={onBuy} className="ipile-wealth-form grid gap-3 rounded-md border border-line bg-surface p-5 md:grid-cols-4">
            <Select
              value={buyId}
              onChange={(event) => setBuyId(event.target.value)}
            >
              {rows.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name}
                </option>
              ))}
            </Select>
            <Select
              value={accountId}
              onChange={(event) => setAccountId(event.target.value)}
            >
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </Select>
            <Input
              placeholder="Buy amount"
              value={buyAmount}
              onChange={(event) => setBuyAmount(event.target.value)}
            />
            <Button type="submit" disabled={pending}>
              Record buy
            </Button>
          </form>
        ) : null}
        </div>
      </ContentContainer>
    </AppShell>
  );
}
