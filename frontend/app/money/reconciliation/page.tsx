"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/shared/AppShell";
import { MoneyOperationsNav } from "@/components/money/MoneyOperationsNav";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import {
  getAccounts,
  getBankConnections,
  getReconciliationCandidates,
  getReconciliationSessions,
  getReconciliationSession,
  syncBankConnection,
  disconnectBankConnection,
  reauthorizeBankConnection,
  matchReconciliationItem,
  postReconciliationItem,
  ignoreReconciliationItem,
  completeReconciliationSession,
  type Account,
  type BankConnection,
  type ReconciliationCandidate,
  type ReconciliationSession,
} from "@/lib/api";

export default function ReconciliationPage() {
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [banks, setBanks] = useState<BankConnection[]>([]);
  const [sessions, setSessions] = useState<ReconciliationSession[]>([]);
  const [active, setActive] = useState<ReconciliationSession | null>(null);
  const [candidateRows, setCandidateRows] = useState<Record<string, ReconciliationCandidate[]>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const [allAccounts, connections, reconciliationSessions] = await Promise.all([
      getAccounts(),
      getBankConnections(),
      getReconciliationSessions(),
    ]);
    setAccounts(allAccounts.filter((account) => account.access_scope === "shared"));
    setBanks(connections);
    setSessions(reconciliationSessions);
    if (active) {
      const refreshed = await getReconciliationSession(active.id);
      setActive(refreshed);
    }
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
    // Initial load only. Mutations explicitly refresh the workspace.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "We couldn't complete that action. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  if (!accounts) return <AppShell><LoadingState /></AppShell>;

  return (
    <AppShell>
      <ContentContainer className="ipile-workspace ipile-money-workspace">
        <PageHeader
          eyebrow="Money"
          title="Bank connections & matching"
          description="Manage connected bank accounts and match statement activity against your household ledger."
        />
        <MoneyOperationsNav />
        {error ? <ErrorState message={error} /> : null}

        <div className="max-w-4xl space-y-8">
          <section className="space-y-4 rounded-2xl border border-line bg-surface p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Primary connection</p>
                <h2 className="text-xl font-semibold">Connect through Gmail</h2>
                <p className="max-w-2xl text-sm text-muted">
                  Gmail is IPÌLẸ̀'s available bank-alert connection method today. Connect your inbox, sync supported bank alerts and review transactions before they enter your ledger.
                </p>
              </div>
              <Link className="inline-flex min-h-10 items-center rounded-full border border-line px-4 text-sm font-medium transition-colors hover:border-accent hover:text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent" href="/money/import">
                Manage Gmail connection
              </Link>
            </div>
            <div className="rounded-xl border border-line bg-canvas p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-medium">Mono bank connection</h3>
                  <p className="mt-1 text-sm text-muted">Direct bank connectivity is planned for a future release.</p>
                </div>
                <span className="rounded-full border border-line px-3 py-1 text-xs font-medium text-muted">Coming soon</span>
              </div>
              <p className="mt-3 text-xs text-muted">
                Mono will be introduced when the required platform regulatory and operational arrangements are in place. It is not available to connect yet.
              </p>
            </div>
          </section>

          <section className="space-y-4 rounded-2xl border border-line bg-surface p-5">
            <div>
              <h2 className="text-xl font-semibold">Existing bank connections</h2>
              <p className="mt-1 text-sm text-muted">Manage any direct bank connections already linked to shared household accounts.</p>
            </div>
            {banks.length === 0 ? (
              <p className="rounded-xl border border-dashed border-line p-4 text-sm text-muted">
                No direct bank connections yet. You can continue importing bank activity through Gmail or a statement file.
              </p>
            ) : banks.map((bank: BankConnection) => (
              <div key={bank.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
                <div className="min-w-0">
                  <p className="font-medium">{bank.institution_name || "Bank"} ···· {bank.masked_account_number || "----"}</p>
                  <p className="mt-1 text-xs text-muted">
                    {bank.status.replaceAll("_", " ")} · {bank.data_status.replaceAll("_", " ")}
                    {bank.last_error ? ` · ${bank.last_error}` : ""}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {bank.status === "active" ? (
                    <Button size="sm" variant="outline" disabled={busy} onClick={() => void act(async () => { const result = await syncBankConnection(bank.id); setActive(await getReconciliationSession(result.session_id)); })}>Sync</Button>
                  ) : null}
                  {bank.status === "reauth_required" ? (
                    <Button size="sm" disabled={busy} onClick={() => void act(async () => { const result = await reauthorizeBankConnection(bank.id); window.location.assign(result.mono_url); })}>Re-authorise</Button>
                  ) : null}
                  {bank.status !== "unlinked" ? (
                    <Button size="sm" variant="outline" disabled={busy} onClick={() => void act(() => disconnectBankConnection(bank.id))}>Disconnect</Button>
                  ) : null}
                </div>
              </div>
            ))}
          </section>

          <section className="space-y-4">
            <div>
              <h2 className="text-xl font-semibold">Reconciliation sessions</h2>
              <p className="mt-1 text-sm text-muted">Review imported statement activity, confirm suggested matches or resolve unmatched items.</p>
            </div>
            {sessions.length === 0 ? (
              <p className="rounded-xl border border-line p-5 text-sm text-muted">
                No reconciliation sessions yet. Upload a bank statement from the Bank activity page to start matching transactions.
              </p>
            ) : sessions.map((session) => (
              <button
                key={session.id}
                type="button"
                className="block w-full rounded-xl border border-line bg-surface p-4 text-left transition-colors hover:border-accent/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                onClick={() => void act(async () => setActive(await getReconciliationSession(session.id)))}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>{session.source.replaceAll("_", " ").toUpperCase()}</strong>
                  <span className="text-xs text-muted">{session.status.replaceAll("_", " ")}</span>
                </div>
                <p className="mt-2 text-sm text-muted">
                  {session.total_rows} items · {session.matched_count} matched · {session.suggested_count} suggested · {session.unmatched_count} unmatched · {session.conflict_count} conflicts
                </p>
              </button>
            ))}
          </section>

          {active ? (
            <section className="space-y-4 rounded-2xl border border-line bg-surface p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-semibold">Review reconciliation</h2>
                  <p className="text-sm text-muted">{active.source.replaceAll("_", " ")} · {active.status.replaceAll("_", " ")}</p>
                </div>
                {active.status === "review" ? (
                  <Button size="sm" variant="outline" disabled={busy} onClick={() => void act(() => completeReconciliationSession(active.id))}>Complete session</Button>
                ) : null}
              </div>
              {active.balance_difference !== null ? <p className="text-sm">Statement balance difference: {active.balance_difference}</p> : null}
              {(active.items || []).map((item) => (
                <article key={item.id} className="space-y-3 border-t border-line py-4 text-sm">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-medium">{item.merchant || item.description || "Transaction"}</p>
                      <p className="text-xs text-muted">{item.date} · {item.type} · {item.status.replaceAll("_", " ")}</p>
                    </div>
                    <strong>{item.currency} {item.amount}</strong>
                  </div>
                  {item.match_reason ? <p className="text-xs text-muted">{item.match_reason}</p> : null}
                  {item.suggested_transaction ? (
                    <div className="rounded-lg bg-canvas p-3 text-xs">
                      Suggested ledger match: {item.suggested_transaction.date} · {item.suggested_transaction.merchant || item.suggested_transaction.description}
                    </div>
                  ) : null}
                  {active.status === "review" && !["matched", "posted", "ignored"].includes(item.status) ? (
                    <div className="flex flex-wrap gap-2">
                      {item.suggested_transaction ? (
                        <Button size="sm" disabled={busy} onClick={() => void act(() => matchReconciliationItem(item.id, item.suggested_transaction!.id))}>Confirm suggested match</Button>
                      ) : null}
                      <Button size="sm" variant="outline" disabled={busy} onClick={() => void act(async () => { const candidates = await getReconciliationCandidates(item.id); setCandidateRows((current) => ({ ...current, [item.id]: candidates })); })}>Find ledger matches</Button>
                      {(candidateRows[item.id] || []).map((transaction) => (
                        <Button key={transaction.id} size="sm" variant="outline" disabled={busy} onClick={() => void act(() => matchReconciliationItem(item.id, transaction.id))}>
                          Match {transaction.date} · {transaction.merchant || transaction.description || transaction.amount}
                        </Button>
                      ))}
                      {item.type !== "transfer" ? (
                        <Button size="sm" variant="outline" disabled={busy} onClick={() => void act(() => postReconciliationItem(item.id))}>Post as new transaction</Button>
                      ) : null}
                      <Button size="sm" variant="ghost" disabled={busy} onClick={() => void act(() => ignoreReconciliationItem(item.id))}>Ignore</Button>
                    </div>
                  ) : null}
                </article>
              ))}
            </section>
          ) : null}
        </div>
      </ContentContainer>
    </AppShell>
  );
}
