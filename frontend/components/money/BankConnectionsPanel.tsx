"use client";

import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import {
  disconnectBankConnection,
  getBankConnections,
  getBankSyncRuns,
  initiateBankConnection,
  reauthorizeBankConnection,
  retryBankSync,
  syncBankConnection,
  type Account,
  type BankConnection,
  type BankSyncRun,
} from "@/lib/api";

export function BankConnectionsPanel({ accounts }: { accounts: Account[] }) {
  const sharedAccounts = useMemo(
    () => accounts.filter((account) => account.access_scope === "shared" && account.status === "active"),
    [accounts],
  );
  const [accountId, setAccountId] = useState("");
  const [connections, setConnections] = useState<BankConnection[]>([]);
  const [runs, setRuns] = useState<Record<string, BankSyncRun[]>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  async function refresh() {
    const rows = await getBankConnections();
    setConnections(rows);
    const histories = await Promise.all(rows.map(async (row) => [
      row.id,
      await getBankSyncRuns(row.id),
    ] as const));
    setRuns(Object.fromEntries(histories));
    if (!accountId && sharedAccounts[0]) setAccountId(sharedAccounts[0].id);
    setLoaded(true);
  }

  useEffect(() => {
    if (!accountId && sharedAccounts[0]) setAccountId(sharedAccounts[0].id);
  }, [accountId, sharedAccounts]);

  useEffect(() => {
    refresh().catch((err: Error) => {
      setError(err.message);
      setLoaded(true);
    });
  }, []);

  async function connect() {
    if (!accountId) return;
    setBusyId("connect");
    setError(null);
    setMessage(null);
    try {
      const result = await initiateBankConnection(accountId);
      window.location.assign(result.mono_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bank linking could not be started.");
      setBusyId(null);
    }
  }

  async function sync(connection: BankConnection) {
    setBusyId(connection.id);
    setError(null);
    setMessage(null);
    try {
      const result = await syncBankConnection(connection.id);
      setMessage(
        `Bank sync completed. ${result.sync_run.fetched_count} provider rows inspected; ${result.sync_run.staged_count} are ready for reconciliation review. No ledger transactions were posted.`,
      );
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bank sync failed. Check the sync history before retrying.");
      await refresh().catch(() => undefined);
    } finally {
      setBusyId(null);
    }
  }

  async function retry(connection: BankConnection, run: BankSyncRun) {
    setBusyId(run.id);
    setError(null);
    setMessage(null);
    try {
      const result = await retryBankSync(connection.id, run.id);
      setMessage(`Retry completed. ${result.sync_run.staged_count} rows are ready for reconciliation review.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retry failed.");
      await refresh().catch(() => undefined);
    } finally {
      setBusyId(null);
    }
  }

  async function reauthorize(connection: BankConnection) {
    setBusyId(connection.id);
    setError(null);
    try {
      const result = await reauthorizeBankConnection(connection.id);
      window.location.assign(result.mono_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bank re-authorisation could not be started.");
      setBusyId(null);
    }
  }

  async function disconnect(connection: BankConnection) {
    if (!window.confirm("Disconnect this bank account? Historical reconciliation records will remain, but future syncs will stop.")) return;
    setBusyId(connection.id);
    setError(null);
    try {
      await disconnectBankConnection(connection.id);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bank disconnect failed.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="space-y-4 rounded-xl border border-line bg-surface p-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Direct bank connectivity</p>
        <h2 className="mt-1 text-xl font-semibold">Connect with Mono</h2>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          Link a shared household account through Mono's secure hosted flow. IPÌLẸ̀ never asks for your bank password. Provider transactions are staged for reconciliation; your ledger and account balance are not silently overwritten.
        </p>
      </div>

      {sharedAccounts.length ? (
        <div className="flex flex-col gap-2 sm:flex-row">
          <Select className="min-w-0 flex-1" value={accountId} onChange={(event) => setAccountId(event.target.value)}>
            {sharedAccounts.map((account) => (
              <option key={account.id} value={account.id}>{account.name} · {account.currency}</option>
            ))}
          </Select>
          <Button type="button" disabled={busyId !== null || !accountId} onClick={() => void connect()}>
            {busyId === "connect" ? "Starting secure link…" : "Connect bank account"}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-muted">Create an active shared household account before linking a bank. Personal accounts cannot be connected to household reconciliation.</p>
      )}

      {error ? <p role="alert" className="rounded-lg border border-danger/30 bg-danger/5 p-3 text-sm text-danger">{error}</p> : null}
      {message ? <p role="status" className="rounded-lg border border-line bg-background p-3 text-sm">{message}</p> : null}

      {!loaded ? <p className="text-sm text-muted">Loading bank connections…</p> : null}
      {loaded && !connections.length ? <p className="text-sm text-muted">No direct bank accounts connected yet. You can still upload statements or connect Gmail bank alerts.</p> : null}

      <div className="space-y-3">
        {connections.map((connection) => {
          const account = sharedAccounts.find((item) => item.id === connection.account_id);
          const history = runs[connection.id] ?? [];
          const latest = history[0];
          const canSync = connection.status === "active" && ["AVAILABLE", "PARTIAL"].includes(connection.data_status);
          return (
            <article key={connection.id} className="space-y-3 rounded-lg border border-line p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-medium">{connection.institution_name || "Connected bank"}{connection.masked_account_number ? ` ···· ${connection.masked_account_number}` : ""}</p>
                  <p className="mt-1 text-xs text-muted">{account?.name || "Household account"} · {connection.currency || account?.currency || "Currency pending"} · {connection.status.replaceAll("_", " ")}</p>
                </div>
                <span className="rounded-full border border-line px-2.5 py-1 text-xs">{connection.data_status}</span>
              </div>
              <div className="grid gap-2 text-xs text-muted sm:grid-cols-3">
                <p>Last successful sync: {connection.last_synced_at ? new Date(connection.last_synced_at).toLocaleString() : "Never"}</p>
                <p>Provider balance snapshot: {connection.provider_balance ?? "Not available"} {connection.currency ?? ""}</p>
                <p>Latest run: {latest ? latest.status.replaceAll("_", " ") : "No sync history"}</p>
              </div>
              {connection.last_error ? <p className="rounded-md border border-danger/30 bg-danger/5 p-2 text-xs text-danger">{connection.last_error}</p> : null}
              <div className="flex flex-wrap gap-2">
                <Button type="button" size="sm" disabled={busyId !== null || !canSync} onClick={() => void sync(connection)}>Sync now</Button>
                {connection.status === "reauth_required" ? <Button type="button" size="sm" variant="outline" disabled={busyId !== null} onClick={() => void reauthorize(connection)}>Re-authorise</Button> : null}
                {connection.status !== "unlinked" ? <Button type="button" size="sm" variant="ghost" disabled={busyId !== null} onClick={() => void disconnect(connection)}>Disconnect</Button> : null}
              </div>
              {history.length ? (
                <details className="border-t border-line pt-3">
                  <summary className="cursor-pointer text-sm font-medium">Sync history ({history.length})</summary>
                  <div className="mt-3 space-y-2">
                    {history.map((run) => (
                      <div key={run.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-background p-3 text-xs">
                        <div className="space-y-1">
                          <p className="font-medium">{run.status.replaceAll("_", " ")} · attempt {run.attempt}</p>
                          <p className="text-muted">{run.started_at ? new Date(run.started_at).toLocaleString() : "Time unavailable"} · {run.fetched_count} fetched · {run.staged_count} staged · {run.duplicate_count} duplicates · {run.rejected_count} rejected</p>
                          {run.error_message ? <p className="text-danger">{run.error_message}</p> : null}
                        </div>
                        {run.status === "failed" && run.attempt < 3 ? <Button type="button" size="sm" variant="outline" disabled={busyId !== null} onClick={() => void retry(connection, run)}>Retry safely</Button> : null}
                      </div>
                    ))}
                  </div>
                </details>
              ) : null}
            </article>
          );
        })}
      </div>
      <p className="text-xs text-muted">Provider balance snapshots are informational. Bank sync creates reconciliation items only; confirm each match or new transaction in the review queue.</p>
    </section>
  );
}
