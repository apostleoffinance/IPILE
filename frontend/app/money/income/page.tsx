"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { IncomeSummary } from "@/components/financial/NetWorthSummary";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { SectionHeader } from "@/components/layouts/SectionHeader";
import { AppShell } from "@/components/shared/AppShell";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { api, type Account, type IncomeSource, type IncomeSourceSummary, type Transaction } from "@/lib/api";
import { moneyString } from "@/lib/forms";

export default function IncomePage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [sources, setSources] = useState<IncomeSource[]>([]);
  const [income, setIncome] = useState<Transaction[]>([]);
  const [sourceSummary, setSourceSummary] = useState<IncomeSourceSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [accountId, setAccountId] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [sourceName, setSourceName] = useState("");
  const [expected, setExpected] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [savingIncome, setSavingIncome] = useState(false);
  const [savingSource, setSavingSource] = useState(false);
  const sourceSubmissionLock = useRef(false);
  const sourceIdempotency = useRef<{ fingerprint: string; key: string } | null>(null);
  const incomeSubmissionLock = useRef(false);
  const incomeIdempotency = useRef<{ fingerprint: string; key: string } | null>(null);

  async function refresh() {
    const [nextAccounts, nextSources, nextIncome, nextSummary] = await Promise.all([
      api.accounts(),
      api.incomeSources(),
      api.income(),
      api.incomeSourceSummary(),
    ]);
    setAccounts(nextAccounts);
    setSources(nextSources);
    setIncome(nextIncome);
    setSourceSummary(nextSummary);
    if (!accountId && nextAccounts[0]) setAccountId(nextAccounts[0].id);
    if (!sourceId && nextSources[0]) setSourceId(nextSources[0].id);
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, []);

  async function recordIncome(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setFormError(null);
    if (!moneyString.safeParse(amount).success) {
      setFormError("Enter a valid amount like 150000.00.");
      return;
    }
    if (incomeSubmissionLock.current) return;
    const body = {
      account_id: accountId,
      amount,
      date,
      income_source_id: sourceId || undefined,
    };
    const fingerprint = JSON.stringify(body);
    if (!incomeIdempotency.current) {
      try {
        const saved = sessionStorage.getItem("ipile:income-idempotency");
        if (saved) incomeIdempotency.current = JSON.parse(saved) as { fingerprint: string; key: string };
      } catch {
        incomeIdempotency.current = null;
      }
    }
    if (!incomeIdempotency.current || incomeIdempotency.current.fingerprint !== fingerprint) {
      incomeIdempotency.current = { fingerprint, key: crypto.randomUUID() };
    }
    const idempotencyKey = incomeIdempotency.current.key;
    try {
      sessionStorage.setItem("ipile:income-idempotency", JSON.stringify(incomeIdempotency.current));
    } catch {
      // The in-memory key still protects retries while this page remains open.
    }
    incomeSubmissionLock.current = true;
    setSavingIncome(true);
    try {
      await api.recordIncome(body, idempotencyKey);
      incomeIdempotency.current = null;
      try {
        sessionStorage.removeItem("ipile:income-idempotency");
      } catch {
        // The completed server response is authoritative if storage is unavailable.
      }
      setAmount("");
      try {
        await refresh();
      } catch {
        setError("Income was saved, but the list could not refresh. Your account balance has been updated.");
      }
    } catch (err) {
      // Keep the same key for a retry of the exact same submission. If the
      // user edits the amount/account/date, the next submit gets a fresh key.
      setError(err instanceof Error ? err.message : "Could not record income.");
    } finally {
      incomeSubmissionLock.current = false;
      setSavingIncome(false);
    }
  }

  async function removeSource(source: IncomeSource) {
    if (!window.confirm(`Delete the income source “${source.name}”? Past income entries will remain in your history.`)) return;
    setError(null);
    try {
      await api.deleteIncomeSource(source.id);
      if (sourceId === source.id) setSourceId("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete income source.");
    }
  }

  async function removeIncome(entry: Transaction) {
    if (!window.confirm(`Delete this income entry of ${entry.currency} ${entry.amount}? The account balance will be reversed.`)) return;
    setError(null);
    try {
      await api.deleteIncome(entry.id);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete income entry.");
    }
  }

  async function addSource(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setFormError(null);
    if (!moneyString.safeParse(expected).success) {
      setFormError("Enter a valid expected amount like 150000.00.");
      return;
    }
    if (sourceSubmissionLock.current) return;
    const body = { name: sourceName.trim(), expected_amount: expected };
    const fingerprint = JSON.stringify(body);
    if (!sourceIdempotency.current) {
      try {
        const saved = sessionStorage.getItem("ipile:income-source-idempotency");
        if (saved) sourceIdempotency.current = JSON.parse(saved) as { fingerprint: string; key: string };
      } catch {
        sourceIdempotency.current = null;
      }
    }
    if (!sourceIdempotency.current || sourceIdempotency.current.fingerprint !== fingerprint) {
      sourceIdempotency.current = { fingerprint, key: crypto.randomUUID() };
    }
    const idempotencyKey = sourceIdempotency.current.key;
    try {
      sessionStorage.setItem("ipile:income-source-idempotency", JSON.stringify(sourceIdempotency.current));
    } catch {
      // The in-memory key still protects retries while this page remains open.
    }
    sourceSubmissionLock.current = true;
    setSavingSource(true);
    try {
      await api.createIncomeSource(body, idempotencyKey);
      sourceIdempotency.current = null;
      try {
        sessionStorage.removeItem("ipile:income-source-idempotency");
      } catch {
        // The completed server response is authoritative if storage is unavailable.
      }
      setSourceName("");
      try {
        await refresh();
      } catch {
        setError("The income source was saved, but the list could not refresh.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create source.");
    } finally {
      sourceSubmissionLock.current = false;
      setSavingSource(false);
    }
  }

  return (
    <AppShell>
      <ContentContainer className="ipile-workspace ipile-money-workspace">
        <PageHeader eyebrow="Money" title="Income" description="What is coming in?" />
        {error ? <ErrorState message={error} /> : null}
        {formError ? <p className="text-sm text-critical" role="alert">{formError}</p> : null}

        <SectionHeader title="Sources" />
        {sources.length ? (
          <>
            <IncomeSummary sources={sources} />
            {sourceSummary ? (
              <section className="mt-4 space-y-3 rounded-xl border border-line bg-surface p-4">
                <div>
                  <h3 className="font-semibold">Expected vs received</h3>
                  <p className="text-xs text-muted">{sourceSummary.period_start} to {sourceSummary.period_end} · expected amounts are adjusted to the selected dates</p>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <p className="text-xs uppercase text-muted">Expected in period</p>
                    <p className="mt-1 text-xl font-semibold"><MoneyAmount amount={sourceSummary.expected_period_total} currency={sourceSummary.currency} /></p>
                    <p className="text-xs text-muted">Monthly run-rate: <MoneyAmount amount={sourceSummary.expected_monthly_total} currency={sourceSummary.currency} /></p>
                  </div>
                  <div>
                    <p className="text-xs uppercase text-muted">Actual received</p>
                    <p className="mt-1 text-xl font-semibold"><MoneyAmount amount={sourceSummary.actual_received_total} currency={sourceSummary.currency} /></p>
                  </div>
                </div>
                <div className="divide-y divide-line">
                  {sourceSummary.sources.map((source) => (
                    <div key={source.source_id} className="flex flex-wrap items-center justify-between gap-3 py-2 text-sm">
                      <div>
                        <p className="font-medium">{source.name}</p>
                        <p className="text-xs text-muted">{source.frequency} · {source.active ? "Active" : "Inactive"}</p>
                      </div>
                      <div className="text-right">
                        <p>Received: <MoneyAmount amount={source.actual_received} currency={source.currency} /></p>
                        <p className="text-xs text-muted">Expected in period: <MoneyAmount amount={source.expected_period} currency={source.currency} /></p>
                        <p className="text-xs text-muted">Monthly run-rate: <MoneyAmount amount={source.expected_monthly} currency={source.currency} /></p>
                      </div>
                    </div>
                  ))}
                </div>
                {sourceSummary.unassigned_income !== "0.00" ? (
                  <p className="text-xs text-muted">Income without an active source or linked source: <MoneyAmount amount={sourceSummary.unassigned_income} currency={sourceSummary.currency} /></p>
                ) : null}
                <p className="text-xs text-muted">{sourceSummary.note}</p>
              </section>
            ) : null}
            <ul className="mt-3 divide-y divide-line rounded-lg border border-line bg-surface" aria-label="Manage income sources">
            {sources.map((source) => (
              <li key={source.id} className="flex items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{source.name}</p>
                  <p className="text-xs text-muted">{source.frequency} · {source.is_active ? "Active" : "Inactive"}</p>
                </div>
                <Button type="button" className="shrink-0" onClick={() => removeSource(source)} aria-label={`Delete ${source.name} income source`}>
                  Delete source
                </Button>
              </li>
            ))}
            </ul>
          </>
        ) : (
          <EmptyState title="No income sources" body="Add an expected source so allocation has a baseline." />
        )}

        <form onSubmit={addSource} className="grid gap-4 border border-line bg-surface p-5 md:grid-cols-3">
          <div>
            <Label htmlFor="income-source">New source</Label>
            <Input
              id="income-source"
              disabled={savingSource}
              required
              className="mt-1"
              value={sourceName}
              onChange={(event) => setSourceName(event.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="income-expected">Expected amount</Label>
            <Input
              id="income-expected"
              disabled={savingSource}
              required
              className="mt-1 tabular"
              value={expected}
              onChange={(event) => setExpected(event.target.value)}
            />
          </div>
          <div className="flex items-end">
            <Button type="submit" disabled={savingSource}>{savingSource ? "Saving source…" : "Add source"}</Button>
          </div>
        </form>

        {accounts.length === 0 ? (
          <EmptyState title="Add an account first" body="Income needs a destination account." />
        ) : (
          <>
            <SectionHeader title="Recognize income" />
            <form onSubmit={recordIncome} className="grid gap-4 border border-line bg-surface p-5 md:grid-cols-2">
              <div>
                <Label htmlFor="rec-account">Account</Label>
                <Select
                  id="rec-account"
                  disabled={savingIncome}
                  className="mt-1"
                  value={accountId}
                  onChange={(event) => setAccountId(event.target.value)}
                >
                  {accounts.map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="rec-source">Source</Label>
                <Select
                  id="rec-source"
                  disabled={savingIncome}
                  className="mt-1"
                  value={sourceId}
                  onChange={(event) => setSourceId(event.target.value)}
                >
                  <option value="">None</option>
                  {sources.map((source) => (
                    <option key={source.id} value={source.id}>
                      {source.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="rec-amount">Amount</Label>
                <Input
                  id="rec-amount"
                  required
                  className="mt-1 tabular"
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                  disabled={savingIncome}
                />
              </div>
              <div>
                <Label htmlFor="rec-date">Date</Label>
                <Input
                  id="rec-date"
                  type="date"
                  disabled={savingIncome}
                  required
                  className="mt-1"
                  value={date}
                  onChange={(event) => setDate(event.target.value)}
                />
              </div>
              <div className="md:col-span-2">
                <Button type="submit" disabled={savingIncome || !accountId}>{savingIncome ? "Saving income…" : "Recognize income"}</Button>
              </div>
            </form>
          </>
        )}

        <SectionHeader title="Recognized" />
        {income.length === 0 ? (
          <EmptyState title="No recognized income" body="Record a cleared income transaction for this household." />
        ) : (
          <ul className="divide-y divide-line rounded-lg border border-line bg-surface" aria-label="Recognized income entries">
            {income.map((entry) => {
              const account = accounts.find((item) => item.id === entry.account_id);
              return (
                <li key={entry.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink">{entry.description || "Income received"}</p>
                    <p className="text-xs text-muted">{entry.date} · {account?.name || "Account"} · {entry.status}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="tabular text-sm font-semibold text-ink">{entry.currency} {entry.amount}</span>
                    <Button type="button" className="shrink-0" onClick={() => removeIncome(entry)} aria-label={`Delete income entry ${entry.amount} on ${entry.date}`}>
                      Delete
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </ContentContainer>
    </AppShell>
  );
}
