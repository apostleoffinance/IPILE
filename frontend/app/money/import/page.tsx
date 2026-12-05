"use client";

import { FormEvent, useEffect, useState } from "react";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { AppShell } from "@/components/shared/AppShell";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import {
  approveEmailImport,
  rejectEmailImport,
  connectGmail,
  disconnectGmail,
  getGmailConnection,
  getGmailDiagnostics,
  getGmailProviders,
  previewGmailReprocessing,
  reprocessGmailRejections,
  getImportPreferences,
  syncGmail,
  updateImportPreferences,
  commitStagedImport,
  confirmStatementReview,
  correctEmailImport,
  getAccounts,
  getImportReview,
  getStatementImportJob,
  previewStatementUpload,
  type Account,
  type ImportJob,
  type GmailConnectionStatus,
  type GmailSyncSummary,
  type GmailDiagnostics,
  type GmailReprocessPreview,
  type ImportAutomationMode,
} from "@/lib/api";

export default function ImportPage() {
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [accountId, setAccountId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [accountSection, setAccountSection] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportJob | null>(null);
  const [statementPollWarning, setStatementPollWarning] = useState(false);
  const [reviewReason, setReviewReason] = useState("");
  const [emailJobs, setEmailJobs] = useState<ImportJob[]>([]);
  const [reviewAccounts, setReviewAccounts] = useState<Record<string, string>>({});
  const [emailCorrections, setEmailCorrections] = useState<Record<string, { amount?: string; date?: string; type?: "income" | "expense"; description?: string; currency?: string }>>({});
  const [gmail, setGmail] = useState<GmailConnectionStatus | null>(null);
  const [gmailBusy, setGmailBusy] = useState(false);
  const [gmailSyncSummary, setGmailSyncSummary] = useState<GmailSyncSummary | null>(null);
  const [gmailDiagnostics, setGmailDiagnostics] = useState<GmailDiagnostics | null>(null);
  const [gmailProviders, setGmailProviders] = useState<{ configured_sender_domains: string[]; required_provider_domains: string[]; missing_provider_domains: string[] } | null>(null);
  const [reprocessPreview, setReprocessPreview] = useState<GmailReprocessPreview | null>(null);
  const [reprocessBusy, setReprocessBusy] = useState(false);
  const [automationMode, setAutomationMode] = useState<ImportAutomationMode>("review_everything");
  const [automationBusy, setAutomationBusy] = useState(false);
  const [activeView, setActiveView] = useState<"overview" | "connections" | "imports" | "review">("overview");

  async function refreshEmailReview() {
    const [jobs, connection] = await Promise.all([
      getImportReview(),
      getGmailConnection().catch(() => null),
    ]);
    if (connection) setGmail(connection);
    const pendingEmailJobs = jobs.filter((job) => job.source === "email");
    setEmailJobs(pendingEmailJobs);
    setReviewAccounts((current) => {
      const next = { ...current };
      for (const job of pendingEmailJobs) {
        if (!next[job.id] && accounts?.length) next[job.id] = accounts.find((account) => account.id === job.result?.suggested_account_id)?.id ?? accounts[0].id;
      }
      return next;
    });
  }

  useEffect(() => {
    getAccounts()
      .then(async (rows) => {
        setAccounts(rows);
        if (rows[0]) setAccountId(rows[0].id);
        try {
          const jobs = await getImportReview();
          setEmailJobs(jobs.filter((job) => job.source === "email"));
        } catch {
          // Keep statement imports usable if the review queue is temporarily unavailable.
        }
        try {
          const [connection, preferences] = await Promise.all([
            getGmailConnection(),
            getImportPreferences(),
          ]);
          setGmail(connection);
          setAutomationMode(preferences.automation_mode);
          if (connection.connected) {
            const [diagnostics, providers] = await Promise.all([getGmailDiagnostics(), getGmailProviders()]);
            setGmailDiagnostics(diagnostics);
            setGmailProviders(providers);
          }
        } catch {
          // Gmail diagnostics are optional; statement imports remain available.
        }
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!result || result.status !== "processing") return;
    let active = true;
    let attempts = 0;
    const poll = async () => {
      try {
        const latest = await getStatementImportJob(result.id);
        if (active) setResult(latest);
      } catch {
        // Keep the last known state visible; the next poll can recover transient API errors.
      }
    };
    const timer = window.setInterval(() => {
      attempts += 1;
      if (attempts >= 45) {
        window.clearInterval(timer);
        if (active) {
          setStatementPollWarning(true);
          setResult((current) => current && current.id === result.id && current.status === "processing"
            ? {
                ...current,
                status: "failed",
                result: {
                  ...current.result,
                  error: "Statement processing has not completed. Check the status again before uploading another copy. Your transactions and balances have not been changed.",
                },
              }
            : current);
        }
        return;
      }
      void poll();
    }, 2_000);
    void poll();
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [result?.id, result?.status]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!accountId || !file) return;
    setPending(true);
    setError(null);
    setResult(null);
    setStatementPollWarning(false);
    try {
      const job = await previewStatementUpload(accountId, file, accountSection || undefined);
      setResult(job);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Could not prepare this import.";
      setError(
        /HTTP 502|HTTP 503|temporarily unavailable|upstream/i.test(message)
          ? "We couldn't finish scanning your statement because the import service is temporarily unavailable. Your transactions and balances have not been changed. Please try again in a moment; if it continues, upload a smaller PDF or your bank's CSV export."
          : message,
      );
    } finally {
      setPending(false);
    }
  }

  async function onRefreshStatementStatus() {
    if (!result) return;
    setStatementPollWarning(false);
    try {
      setResult(await getStatementImportJob(result.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not refresh statement status.");
    }
  }

  async function onContinueStatementSection() {
    if (!accountId || !file || !accountSection) return;
    setPending(true);
    setError(null);
    setResult(null);
    setStatementPollWarning(false);
    try {
      setResult(await previewStatementUpload(accountId, file, accountSection));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not prepare this statement section.");
    } finally {
      setPending(false);
    }
  }

  async function onCommit(jobId: string) {
    if (!accountId) return;
    setPending(true);
    setError(null);
    try {
      setResult(await commitStagedImport(jobId, accountId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not confirm this import.");
    } finally {
      setPending(false);
    }
  }

  async function onConfirmStatementReview() {
    if (!result || reviewReason.trim().length < 20) return;
    setPending(true);
    setError(null);
    try {
      const reviewed = await confirmStatementReview(result.id, reviewReason.trim());
      setResult(reviewed);
      setReviewReason("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record your statement review.");
    } finally {
      setPending(false);
    }
  }

  async function onConnectGmail() {
    setGmailBusy(true);
    setError(null);
    try {
      const result = await connectGmail();
      window.location.assign(result.authorization_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Gmail connection.");
      setGmailBusy(false);
    }
  }

  async function onSyncGmail() {
    setGmailBusy(true);
    setError(null);
    try {
      setGmailSyncSummary(await syncGmail());
      await refreshEmailReview();
      setGmail(await getGmailConnection());
      setGmailDiagnostics(await getGmailDiagnostics());
      setGmailProviders(await getGmailProviders());
      setReprocessPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sync Gmail.");
    } finally {
      setGmailBusy(false);
    }
  }

  async function onPreviewGmailReprocessing() {
    setReprocessBusy(true);
    setError(null);
    try {
      setReprocessPreview(await previewGmailReprocessing({ limit: 100 }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not preview rejected-alert recovery.");
    } finally {
      setReprocessBusy(false);
    }
  }

  async function onApplyGmailReprocessing() {
    if (!reprocessPreview || !window.confirm("Reprocess these rejected Gmail alerts? Recovered items will enter manual review only and will not be posted automatically.")) return;
    setReprocessBusy(true);
    setError(null);
    try {
      await reprocessGmailRejections({ limit: reprocessPreview.scanned });
      setReprocessPreview(null);
      setGmail(await getGmailConnection());
      setGmailDiagnostics(await getGmailDiagnostics());
      await refreshEmailReview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reprocess rejected alerts.");
    } finally {
      setReprocessBusy(false);
    }
  }

  async function onDisconnectGmail() {
    setGmailBusy(true);
    setError(null);
    try {
      await disconnectGmail();
      const connection = await getGmailConnection();
      setGmail(connection);
      setGmailDiagnostics(null);
      setGmailProviders(null);
      setReprocessPreview(null);
      await refreshEmailReview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not disconnect Gmail.");
    } finally {
      setGmailBusy(false);
    }
  }

  async function onAutomationChange(value: ImportAutomationMode) {
    const previousMode = automationMode;
    setAutomationMode(value);
    setAutomationBusy(true);
    setError(null);
    try {
      const saved = await updateImportPreferences(value);
      setAutomationMode(saved.automation_mode);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update automation preferences.");
      setAutomationMode(previousMode);
    } finally {
      setAutomationBusy(false);
    }
  }

  async function onCorrectEmail(job: ImportJob) {
    const row = job.result?.rows?.[0];
    if (!row || !accounts) return;
    const correction = emailCorrections[job.id] ?? {};
    setPending(true);
    setError(null);
    try {
      await correctEmailImport(job.id, {
        amount: correction.amount ?? String(row.amount),
        date: correction.date ?? String(row.date),
        type: correction.type ?? (row.type as "income" | "expense"),
        description: correction.description ?? String(row.description ?? ""),
        currency: correction.currency ?? row.currency ?? accounts.find((account) => account.id === reviewAccounts[job.id])?.currency,
      });
      await refreshEmailReview();
      setEmailCorrections((current) => {
        const next = { ...current };
        delete next[job.id];
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save these corrections.");
    } finally {
      setPending(false);
    }
  }

  async function onApproveEmail(job: ImportJob) {
    const destination = reviewAccounts[job.id];
    if (!destination) return;
    setPending(true);
    setError(null);
    try {
      await approveEmailImport(job.id, destination);
      await refreshEmailReview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not approve this bank alert.");
    } finally {
      setPending(false);
    }
  }

  async function onApproveAllEmail() {
    if (!pendingEmailJobs.length || pending) return;
    const ready = pendingEmailJobs.filter((job) => Boolean(reviewAccounts[job.id]));
    if (!ready.length) return;
    if (!window.confirm(`Approve and add all ${ready.length} bank alerts to their selected accounts? This will update your household ledger and balances.`)) return;
    setPending(true);
    setError(null);
    const failures: string[] = [];
    try {
      for (const job of ready) {
        try {
          await approveEmailImport(job.id, reviewAccounts[job.id]);
        } catch (err) {
          failures.push(`${job.filename || job.id}: ${err instanceof Error ? err.message : "Approval failed"}`);
        }
      }
      await refreshEmailReview();
      if (failures.length) setError(`${ready.length - failures.length} alert(s) added. ${failures.length} could not be added: ${failures.slice(0, 3).join("; ")}`);
    } finally {
      setPending(false);
    }
  }

  async function onRejectEmail(job: ImportJob) {
    if (pending || !window.confirm("Reject and remove this bank alert from the pending review list? It will not be added to your ledger.")) return;
    setPending(true);
    setError(null);
    try {
      await rejectEmailImport(job.id);
      await refreshEmailReview();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reject this bank alert.");
    } finally {
      setPending(false);
    }
  }

  const pendingEmailJobs = emailJobs.filter((job) => job.status === "pending_review");
  const rejectedEmailJobs = emailJobs.filter((job) => job.status === "rejected");
  const historicalGmailRejections = rejectedEmailJobs.filter((job) => job.result?.provider === "gmail");

  if (!accounts) return <AppShell><LoadingState /></AppShell>;

  return (
    <AppShell>
      <ContentContainer className="ipile-workspace ipile-money-workspace">
        <PageHeader
          eyebrow="Money"
          title="Reconciliation & banks"
          description="Connect your bank alerts or upload a statement. Review imported activity and match it against your household records."
        />
        {error ? <ErrorState message={error} /> : null}
        <div className="max-w-6xl space-y-8">

          <div className="mb-7 space-y-5">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Your financial connections</p>
                <p className="mt-1 max-w-2xl text-sm text-muted">Bring bank activity into one place, then review and reconcile it before it changes your household ledger.</p>
              </div>
              <span className="rounded-full border border-line px-3 py-1.5 text-xs text-muted">{gmail?.connected ? "1 active connection" : "No active connections"}</span>
            </div>
            <nav aria-label="Reconciliation workspace" className="grid grid-cols-2 gap-2 rounded-xl border border-line bg-surface p-1 sm:grid-cols-4">
              {([
                {id:"overview",label:"Overview"},
                {id:"connections",label:"Connections"},
                {id:"imports",label:"Statement imports"},
                {id:"review",label:"Review & reconcile"},
              ] as const).map((item) => (
                <button key={item.id} type="button" onClick={() => setActiveView(item.id)}
                  aria-current={activeView === item.id ? "page" : undefined}
                  className={"min-h-10 rounded-lg px-3 py-2 text-sm font-medium transition-colors " + (activeView === item.id ? "bg-accent text-white shadow-sm" : "text-muted hover:bg-surface-subtle hover:text-foreground")}>
                  {item.label}
                  {item.id === "review" && pendingEmailJobs.length > 0 ? <span className="ml-2 rounded-full bg-warning/15 px-1.5 py-0.5 text-[10px]">{pendingEmailJobs.length}</span> : null}
                </button>
              ))}
            </nav>
          </div>
          {activeView === "overview" ? (
            <div className="space-y-6">
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                {[
                  {label:"Active connections",value:gmail?.connected ? "1" : "0",detail:gmail?.connected ? "Gmail is connected" : "Connect an inbox to begin"},
                  {label:"Awaiting review",value:String(gmail?.review_queue.pending_review ?? pendingEmailJobs.length),detail:"Alerts that need your approval"},
                  {label:"Added to ledger",value:String(gmailDiagnostics?.totals.approved ?? 0),detail:"Approved bank alerts"},
                  {label:"Last synchronised",value:gmail?.last_sync_at ? new Date(gmail.last_sync_at).toLocaleDateString() : "Not yet",detail:gmail?.last_sync_at ? new Date(gmail.last_sync_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}) : "Sync Gmail to check for alerts"},
                ].map((metric) => (
                  <article key={metric.label} className="rounded-xl border border-line bg-surface p-4">
                    <p className="text-xs text-muted">{metric.label}</p>
                    <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums">{metric.value}</p>
                    <p className="mt-1 text-xs text-muted">{metric.detail}</p>
                  </article>
                ))}
              </div>
              <div className="grid gap-4 lg:grid-cols-2">
                <button type="button" onClick={() => setActiveView("connections")} className="group rounded-xl border border-line bg-surface p-5 text-left transition-colors hover:border-accent/60">
                  <span className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">01 · Connect</span>
                  <span className="mt-2 block text-lg font-semibold">Manage bank connections</span>
                  <span className="mt-1 block text-sm text-muted">Connect Gmail, synchronise supported bank alerts and manage automation preferences.</span>
                  <span className="mt-4 block text-sm font-semibold text-accent">Open connections →</span>
                </button>
                <button type="button" onClick={() => setActiveView("imports")} className="group rounded-xl border border-line bg-surface p-5 text-left transition-colors hover:border-accent/60">
                  <span className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">02 · Import</span>
                  <span className="mt-2 block text-lg font-semibold">Upload a bank statement</span>
                  <span className="mt-1 block text-sm text-muted">Extract, validate and preview PDF, CSV or supported image statements before importing.</span>
                  <span className="mt-4 block text-sm font-semibold text-accent">Start an import →</span>
                </button>
                <button type="button" onClick={() => setActiveView("review")} className="group rounded-xl border border-line bg-surface p-5 text-left transition-colors hover:border-accent/60 lg:col-span-2">
                  <span className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">03 · Review</span>
                  <span className="mt-2 block text-lg font-semibold">Review incoming activity</span>
                  <span className="mt-1 block text-sm text-muted">{pendingEmailJobs.length ? pendingEmailJobs.length + " alert(s) are waiting for your approval." : "No alerts are currently waiting for approval."} Nothing enters your ledger until the required approval is complete.</span>
                  <span className="mt-4 block text-sm font-semibold text-accent">Open review queue →</span>
                </button>
              </div>
              <div className="rounded-xl border border-line p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><p className="font-semibold">Your data stays under your control</p><p className="mt-1 text-sm text-muted">IPÌLẸ̀ never guesses amounts, currencies or destination accounts. Uncertain activity stays out of your ledger until reviewed.</p></div>
                  <span className="rounded-full bg-success/10 px-3 py-1 text-xs font-medium text-success">Approval protected</span>
                </div>
              </div>
            </div>
          ) : null}
          {activeView === "connections" && (
          <section className="space-y-4 border border-line p-4">
            <div><p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Recommended</p><h2 className="mt-1 text-xl font-semibold">Connect Gmail</h2></div>
            <p className="text-sm text-muted">
              Connect the inbox where your bank alerts arrive. IPÌLẸ̀ reads supported bank notifications using read-only access. You stay in control of what gets added to your ledger.
            </p>
            <div className="space-y-3 rounded-xl border border-line bg-background p-4">
              {gmail?.connected ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-sm font-semibold">Gmail · {gmail.email_address}</p><span className="rounded-full bg-success/10 px-2.5 py-1 text-xs font-medium text-success">Connected</span></div>
                  <p className="text-xs text-muted">Your inbox is securely connected. IPÌLẸ̀ can read supported bank alerts but cannot send, change or delete your emails.</p>
                  <div className="flex flex-wrap gap-2">
                    <Button type="button" size="sm" variant="outline" disabled={gmailBusy} onClick={() => void onSyncGmail()}>{gmailBusy ? "Syncing..." : "Sync now"}</Button>
                    <Button type="button" size="sm" variant="ghost" disabled={gmailBusy} onClick={() => void onDisconnectGmail()}>Disconnect</Button>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
                    <div className="text-xs">
                      <p className="text-muted">Last synced</p>
                      <p className="font-medium">{gmail.last_sync_at ? new Date(gmail.last_sync_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "No successful sync yet"}</p>
                    </div>
                    <span className={gmail.last_error ? "text-xs font-medium text-danger" : "text-xs font-medium text-success"}>
                      {gmail.last_error ? "Connection needs attention" : "Inbox connected"}
                    </span>
                  </div>
                  {gmail.last_error ? <div className="rounded-lg border border-danger/30 bg-danger/5 p-3 text-sm"><p className="font-medium">We couldn't complete the last sync</p><p className="mt-1 text-xs text-muted">Your inbox is still connected. Try syncing again, or reconnect Gmail if the problem continues.</p></div> : null}
                  <div className="grid grid-cols-2 gap-2">
                    <div className="rounded-lg bg-muted/30 p-3">
                      <p className="text-2xl font-semibold tabular-nums">{gmail.review_queue.pending_review}</p>
                      <p className="text-xs text-muted">Awaiting your review</p>
                    </div>
                    <div className="rounded-lg bg-surface-subtle p-3">
                      <p className="text-2xl font-semibold tabular-nums">{gmailDiagnostics?.totals.approved ?? 0}</p>
                      <p className="text-xs text-muted">Added to your ledger</p>
                    </div>
                  </div>
                  {gmail.review_queue.pending_review > 0 ? (
                    <div className="rounded-lg border border-line p-3">
                      <p className="text-sm font-medium">You have transactions to review</p>
                      <p className="mt-1 text-xs text-muted">Review your bank alerts before they are added to your household ledger.</p>
                      <Button type="button" size="sm" className="mt-3" onClick={() => document.getElementById("incoming-bank-alert-review")?.scrollIntoView({ behavior: "smooth", block: "start" })}>Review transactions</Button>
                    </div>
                  ) : (
                    <p className="text-xs text-muted">New supported bank alerts will appear here after syncing.</p>
                  )}
                  <details className="group border-t border-line pt-3">
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-medium">
                      <span>Advanced connection details</span>
                      <span className="text-muted transition-transform group-open:rotate-180">⌄</span>
                    </summary>
                    <div className="mt-3 space-y-3">
                      {(gmail.last_sync_summary || gmailSyncSummary) ? (() => { const summary = gmail.last_sync_summary ?? gmailSyncSummary!; return <div className="rounded-lg bg-surface-subtle p-3 text-xs text-muted"><p className="font-medium text-foreground">Most recent sync</p><p className="mt-1">{summary.scanned} emails checked · {summary.queued} sent for review · {summary.auto_posted} added automatically · {summary.rejected} could not be processed · {summary.ignored} ignored · {summary.duplicate} duplicates skipped</p></div>; })() : null}
                      {gmailDiagnostics ? (
                        <div className="space-y-3 text-xs">
                          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                            <div><p className="text-muted">Awaiting review</p><p className="font-semibold">{gmailDiagnostics.totals.pending_review}</p></div>
                            <div><p className="text-muted">Rejected</p><p className="font-semibold">{gmailDiagnostics.totals.rejected}</p></div>
                            <div><p className="text-muted">Can be retried</p><p className="font-semibold">{gmailDiagnostics.totals.recoverable_rejected}</p></div>
                            <div><p className="text-muted">Ignored</p><p className="font-semibold">{gmailDiagnostics.totals.ignored}</p></div>
                          </div>
                          <div className="space-y-1">
                            <p className="font-medium">Supported bank senders</p>
                            <p className="text-muted">{gmailProviders?.required_provider_domains.join(" · ") || "Provider information unavailable"}</p>
                            {gmailProviders?.missing_provider_domains.length ? <p className="text-danger">Some supported senders are not configured: {gmailProviders.missing_provider_domains.join(", ")}</p> : <p className="text-muted">Supported bank sender domains are configured.</p>}
                          </div>
                          <div className="space-y-1">
                            <p className="font-medium">Why some alerts were not imported</p>
                            {Object.entries(gmailDiagnostics.rejections_by_category).length ? Object.entries(gmailDiagnostics.rejections_by_category).map(([category, count]) => <p key={category} className="text-muted">{category.replaceAll("_", " ")} · {count}</p>) : <p className="text-muted">No rejected alerts.</p>}
                          </div>
                          <Button type="button" size="sm" variant="outline" disabled={reprocessBusy || gmailDiagnostics.totals.recoverable_rejected === 0} onClick={() => void onPreviewGmailReprocessing()}>{reprocessBusy ? "Checking..." : "Check whether rejected alerts can be recovered"}</Button>
                        </div>
                      ) : null}
                      {reprocessPreview ? (
                        <div className="space-y-2 rounded border border-line p-3 text-xs">
                          <p className="font-medium">Recovery check · {reprocessPreview.scanned} alerts checked</p>
                          {Object.entries(reprocessPreview.outcomes).map(([outcome, count]) => <p key={outcome} className="text-muted">{outcome.replaceAll("_", " ")} · {count}</p>)}
                          <div className="max-h-72 space-y-2 overflow-y-auto rounded border border-line p-2">
                            {reprocessPreview.items.map((item) => (
                              <div key={item.import_job_id} className="space-y-1 border-b border-line pb-2 last:border-0 last:pb-0">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <p className="font-medium">{item.subject || "Untitled bank alert"}</p>
                                  <span className={item.outcome === "recoverable" ? "text-success" : item.outcome === "duplicate" ? "text-muted" : "text-danger"}>{item.outcome.replaceAll("_", " ")}</span>
                                </div>
                                <p className="text-muted">{item.sender || "Unknown sender"}</p>
                                {item.amount ? <p className="text-muted">Parsed: {item.amount} {item.currency ?? "currency not stated"} · {item.direction ?? "direction unavailable"} · {item.date ?? "date unavailable"}</p> : null}
                                {item.reason ? <p className="text-danger">{item.reason}</p> : null}
                              </div>
                            ))}
                            {!reprocessPreview.items.length ? <p className="text-muted">No individual alert details were returned.</p> : null}
                          </div>
                          <p className="text-muted">Recovered alerts return to manual review. They are not added to your ledger automatically.</p>
                          <div className="flex gap-2">
                            <Button type="button" size="sm" disabled={reprocessBusy || !reprocessPreview.outcomes.recoverable} onClick={() => void onApplyGmailReprocessing()}>Recover eligible alerts</Button>
                            <Button type="button" size="sm" variant="ghost" disabled={reprocessBusy} onClick={() => setReprocessPreview(null)}>Close</Button>
                          </div>
                        </div>
                      ) : null}
                    </div>
                  </details>
                </>
              ) : (
                <>
                  <p className="text-sm font-medium">Gmail · Recommended</p>
                  <p className="text-xs text-muted">Connect the inbox where your bank alerts already arrive. Google grants read-only Gmail access; IPÌLẸ̀ processes only configured trusted bank-sender domains. You approve access through Google.</p>
                  <Button type="button" disabled={gmailBusy} onClick={() => void onConnectGmail()}>{gmailBusy ? "Connecting..." : "Connect Gmail"}</Button>
                </>
              )}
            </div>
            <p className="text-xs text-muted">
              Only verified bank sender domains are accepted. Alerts with unclear amounts or dates are held for review as rejected items. Email attachments are not imported automatically.
            </p>
          </section>
          )}


          {activeView === "connections" && (
          <section className="space-y-3 rounded-xl border border-line bg-surface p-4">
            <div>
              <h2 className="font-semibold">2. Automation preferences</h2>
              <p className="mt-1 text-sm text-muted">Choose how bank alerts are handled after validation. You can change this at any time.</p>
            </div>
            <div className="grid gap-3" role="radiogroup" aria-label="Transaction automation">
              {([
                { value: "review_everything", title: "Manual review", description: "Every bank alert waits for your approval before it enters your household ledger.", note: "You approve every transaction." },
                { value: "auto_trusted", title: "Automatic for verified alerts", description: "IPÌLẸ̀ records only alerts with a verified sender, high-confidence transaction details and an exact institution/account match.", note: "Anything uncertain remains in review." },
              ] as const).map((option) => {
                const selected = option.value === "review_everything" ? automationMode === "review_everything" : automationMode !== "review_everything";
                return (
                  <button key={option.value} type="button" role="radio" aria-checked={selected} disabled={automationBusy}
                    onClick={() => void onAutomationChange(option.value)}
                    className={"w-full rounded-lg border p-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 " + (selected ? "border-accent bg-surface" : "border-line bg-surface hover:border-muted")}>
                    <span className="flex items-start gap-3">
                      <span className={"mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border " + (selected ? "border-accent" : "border-muted")}>
                        {selected ? <span className="h-2 w-2 rounded-full bg-accent" /> : null}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-2 font-medium">{option.title}{option.value === "review_everything" ? <span className="rounded-full bg-surface-muted px-2 py-0.5 text-[10px] font-medium text-muted">Recommended</span> : null}</span>
                        <span className="mt-1 block text-sm text-muted">{option.description}</span>
                        <span className="mt-2 block text-xs text-muted">{option.note}</span>
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
            <p className="text-xs text-muted">IPÌLẸ̀ never guesses transaction amounts, currencies or destination accounts. Uncertain alerts are held for review regardless of this preference.</p>
          </section>
          )}

          {activeView === "review" && (
          <section className="space-y-4 border border-line p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-semibold">3. Review incoming bank alerts</h2>
                <p className="mt-1 text-xs text-muted">{pendingEmailJobs.length} alert{pendingEmailJobs.length === 1 ? "" : "s"} awaiting your approval</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {pendingEmailJobs.length > 1 ? <Button type="button" size="sm" disabled={pending || pendingEmailJobs.every((job) => !reviewAccounts[job.id])} onClick={() => void onApproveAllEmail()}>{pending ? "Processing..." : `Approve all (${pendingEmailJobs.length})`}</Button> : null}
                <Button type="button" size="sm" variant="outline" onClick={() => void refreshEmailReview()}>Refresh</Button>
              </div>
            </div>
            {pendingEmailJobs.length === 0 ? (
              <EmptyState
                title="No email alerts awaiting review"
                body={rejectedEmailJobs.length ? "There are no actionable alerts right now. Older rejected messages are retained in the collapsed history below; they are not new sync results." : "Forward a bank transaction alert to your private IPÌLẸ̀ address. New alerts will appear here."}
              />
            ) : pendingEmailJobs.map((job) => {
              const row = job.result?.rows?.[0];
              return (
                <article key={job.id} className="space-y-3 border border-line p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-medium">{job.filename || "Bank alert"}</p>
                    <span className="text-xs uppercase text-muted">{job.status.replaceAll("_", " ")}</span>
                  </div>
                  <p className="text-xs text-muted">From: {String(job.result?.sender ?? "Unknown sender")}</p>
                  {job.result?.received_at ? <p className="text-xs text-muted">Received {new Date(job.result.received_at).toLocaleString()} · Processed {job.result.processed_at ? new Date(job.result.processed_at).toLocaleString() : "time unavailable"}</p> : null}
                  {row ? (
                    <div className="grid gap-1 text-sm sm:grid-cols-2">
                      <p>{row.date} · {row.type} · {row.currency ?? "Currency not detected"}</p>
                      <p className="font-semibold">{row.amount}</p>
                      <p className="text-muted sm:col-span-2">{row.description || row.merchant || "Bank transaction"}</p>
                      {row.category_name ? <p className="text-xs text-muted sm:col-span-2">Suggested category: {row.category_name}</p> : null}
                      {job.result?.intelligence ? (
                        <div className="text-xs text-muted sm:col-span-2">
                          <p>Confidence: {job.result.intelligence.confidence_score}/100 · {job.result.intelligence.confidence_band}</p>
                          {job.result.intelligence.review_reasons.map((reason) => <p key={reason}>• {reason}</p>)}
                        </div>
                      ) : null}
                      {row.external_id ? <p className="text-xs text-muted sm:col-span-2">Reference: {row.external_id}</p> : null}
                    </div>
                  ) : null}
                  <div className="space-y-2">
                    <div className="grid gap-2 sm:grid-cols-2">
                      <label className="block text-sm">
                        <span className="text-muted">Amount</span>
                        <Input className="mt-1" inputMode="decimal" value={emailCorrections[job.id]?.amount ?? String(row?.amount ?? "")} onChange={(event) => setEmailCorrections((current) => ({ ...current, [job.id]: { ...current[job.id], amount: event.target.value } }))} />
                      </label>
                      <label className="block text-sm">
                        <span className="text-muted">Transaction date</span>
                        <Input className="mt-1" type="date" value={emailCorrections[job.id]?.date ?? String(row?.date ?? "")} onChange={(event) => setEmailCorrections((current) => ({ ...current, [job.id]: { ...current[job.id], date: event.target.value } }))} />
                      </label>
                      <label className="block text-sm">
                        <span className="text-muted">Direction</span>
                        <Select className="mt-1" value={emailCorrections[job.id]?.type ?? row?.type ?? "expense"} onChange={(event) => setEmailCorrections((current) => ({ ...current, [job.id]: { ...current[job.id], type: event.target.value as "income" | "expense" } }))}>
                          <option value="income">Money in</option>
                          <option value="expense">Money out</option>
                        </Select>
                      </label>
                      <label className="block text-sm">
                        <span className="text-muted">Description</span>
                        <Input className="mt-1" value={emailCorrections[job.id]?.description ?? String(row?.description ?? "")} onChange={(event) => setEmailCorrections((current) => ({ ...current, [job.id]: { ...current[job.id], description: event.target.value } }))} />
                      </label>
                      <label className="block text-sm">
                        <span className="text-muted">Transaction currency</span>
                        <Select className="mt-1" value={emailCorrections[job.id]?.currency ?? row?.currency ?? (accounts.find((account) => account.id === reviewAccounts[job.id])?.currency ?? "")} onChange={(event) => setEmailCorrections((current) => ({ ...current, [job.id]: { ...current[job.id], currency: event.target.value } }))}>
                          {[...new Set(accounts.map((account) => account.currency))].map((currency) => <option key={currency} value={currency}>{currency}</option>)}
                        </Select>
                      </label>
                    </div>
                    <Button type="button" variant="outline" disabled={pending} onClick={() => void onCorrectEmail(job)}>Save corrections</Button>
                    <label className="block text-sm">
                      <span className="text-muted">Post to account</span>
                      <Select className="mt-1" value={reviewAccounts[job.id] ?? (accounts.some((account) => account.id === job.result?.suggested_account_id) ? String(job.result?.suggested_account_id) : accounts[0]?.id) ?? ""} onChange={(event) => setReviewAccounts((current) => ({ ...current, [job.id]: event.target.value }))}>
                        {accounts.map((account) => <option key={account.id} value={account.id}>{account.name} · {account.currency}</option>)}
                      </Select>
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <Button type="button" disabled={pending || accounts.length === 0} onClick={() => void onApproveEmail(job)}>{pending ? "Processing..." : "Approve and add transaction"}</Button>
                      <Button type="button" variant="outline" disabled={pending} onClick={() => void onRejectEmail(job)}>Reject alert</Button>
                    </div>
                  </div>
                </article>
              );
            })}
            {rejectedEmailJobs.length > 0 ? (
              <details className="rounded-md border border-line p-3">
                <summary className="cursor-pointer text-sm font-medium">
                  Rejected alert history · {rejectedEmailJobs.length}
                </summary>
                <div className="mt-3 space-y-3">
                  <p className="text-xs text-muted">
                    These are previously rejected imports, not fresh sync results. They remain stored for diagnostics and can be reconsidered when the relevant inbox is connected.
                  </p>
                  {!gmail?.connected && historicalGmailRejections.length > 0 ? (
                    <p className="text-xs text-muted">
                      Gmail is currently disconnected. {historicalGmailRejections.length} historical Gmail alert(s) are retained, but cannot be fetched or recovered until you reconnect the inbox.
                    </p>
                  ) : null}
                  {rejectedEmailJobs.map((job) => (
                    <article key={job.id} className="space-y-2 rounded-md border border-line bg-surface p-3 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="font-medium">{job.filename || "Bank alert"}</p>
                        <span className="text-xs uppercase text-muted">Rejected</span>
                      </div>
                      <p className="text-xs text-muted">From: {String(job.result?.sender ?? "Unknown sender")}</p>
                      <div className="grid gap-1 text-xs text-muted sm:grid-cols-2">
                        <p>Subject: {job.result?.subject ?? job.filename ?? "Bank alert"}</p>
                        <p>Received: {job.result?.received_at ? new Date(job.result.received_at).toLocaleString() : "Timestamp unavailable"}</p>
                        <p>Processed: {job.result?.processed_at ? new Date(job.result.processed_at).toLocaleString() : "Timestamp unavailable"}</p>
                        <p>Source: {(job.result?.provider ?? job.source).toUpperCase()}</p>
                        <p>Failure category: {(job.result?.rejection?.category ?? "unsupported_format").replaceAll("_", " ")}</p>
                      </div>
                      <p>{job.result?.rejection?.reason ?? job.result?.errors?.[0] ?? "This alert could not be parsed safely."}</p>
                      <p className="text-xs text-muted">No transaction or balance was changed.</p>
                    </article>
                  ))}
                </div>
              </details>
            ) : null}
            <p className="text-xs text-muted">Approval is required before an alert changes your transaction history or account balance.</p>
          </section>
          )}


          {activeView === "connections" && (
          <section className="space-y-3 rounded-xl border border-line bg-surface p-4" aria-labelledby="mono-connection-title">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Direct bank connection</p>
                <h2 id="mono-connection-title" className="text-xl font-semibold">Connect with Mono</h2>
                <p className="max-w-2xl text-sm text-muted">Connect a bank account directly when this service becomes available. Mono is not yet enabled for IPÌLẸ̀.</p>
              </div>
              <span className="rounded-full border border-line px-3 py-1 text-xs font-medium text-muted">Coming soon</span>
            </div>
            <p className="text-xs text-muted">We will introduce direct bank connectivity after the required regulatory and operational arrangements are in place. Your Gmail and document-upload options remain available in the meantime.</p>
          </section>
          )}


          {activeView === "imports" && (
          <section id="bank-alert-connection" className="space-y-4 rounded-xl border border-line bg-surface p-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Alternative import</p>
              <h2 className="text-xl font-semibold">Document upload</h2>
              <p className="mt-1 text-sm text-muted">Upload a bank statement to extract transactions for review. PDF, CSV and supported image formats are detected automatically.</p>
            </div>
            {accounts.length === 0 ? (
              <EmptyState title="Add an account first" body="Imports are reviewed and posted against a household bank or cash account." />
            ) : (
              <>
                <form className="space-y-4" onSubmit={onSubmit}>
                  <label className="block text-sm">
                    <span className="text-muted">Destination account</span>
                    <Select className="mt-1" value={accountId} onChange={(event) => setAccountId(event.target.value)}>
                      {accounts.map((account) => <option key={account.id} value={account.id}>{account.name} · {account.currency}</option>)}
                    </Select>
                  </label>
                  <label className="block text-sm">
                    <span className="text-muted">Choose your bank statement file (PDF recommended · CSV, PNG, JPEG or WebP · max 10 MB)</span>
                    <input className="mt-2 block w-full rounded-lg border border-line bg-surface p-3 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-surface-muted file:px-3 file:py-2 file:text-sm" type="file" accept=".csv,.pdf,.png,.jpg,.jpeg,.webp,application/pdf,text/csv,image/png,image/jpeg,image/webp" onChange={(event) => { setFile(event.target.files?.[0] ?? null); setAccountSection(""); setResult(null); setStatementPollWarning(false); }} required />
                  </label>
                  {file ? <p className="text-xs text-muted">Selected: {file.name} · {(file.size / (1024 * 1024)).toFixed(2)} MB</p> : null}
                  <p className="text-xs text-muted">PDFs with selectable text are extracted directly. Scanned PDFs and statement images are processed with OCR. CSV files are detected automatically. Your transactions are staged for review; nothing enters your ledger or changes your balance until you confirm.</p>
                  <Button type="submit" disabled={pending || !file}>{pending ? "Preparing statement..." : "Scan and preview transactions"}</Button>
                </form>
                {result ? (
                  <div className="space-y-3 border border-line px-4 py-3 text-sm">
                    <p className="font-medium">{result.source} · {result.status.replaceAll("_", " ")}</p>
                    {result.result?.extraction_method ? <p className="text-xs text-muted">{result.result.extraction_method === "pdf_ocr" || result.result.extraction_method === "image_ocr" ? "Scanned document · OCR extraction" : result.result.extraction_method === "pdf_table" || result.result.extraction_method === "pdf_text" ? "PDF text and table extraction" : result.result.extraction_method === "csv" ? "CSV transaction extraction" : "Statement text extraction"}</p> : null}
                    {result.status === "processing" ? (
                      <div className="space-y-2"><p className="text-sm text-muted">{statementPollWarning ? "This statement is still queued, but processing has taken longer than expected. The processing service may be unavailable. Your transactions and balances have not been changed." : result.result?.processing_stage === "retrying" ? "The processor encountered a temporary issue and is retrying this statement safely." : result.result?.processing_stage === "processing" ? "The statement is being extracted and validated in the background. This page will update automatically." : "Your statement has been safely received and queued. Extraction will begin when the processing service picks it up."} No transactions have been posted to your ledger.</p>{statementPollWarning ? <Button type="button" size="sm" variant="outline" onClick={() => void onRefreshStatementStatus()}>Check processing status</Button> : null}</div>
                    ) : result.status === "failed" ? (
                      <div className="space-y-2">
                        <p role="alert" className="text-sm text-red-700">{result.result?.error || "Statement extraction failed. No transactions were staged or posted."}</p>
                        {statementPollWarning ? <Button type="button" size="sm" variant="outline" onClick={() => void onRefreshStatementStatus()}>Check processing status</Button> : null}
                      </div>
                    ) : result.status === "needs_section_selection" ? (
                      <>
                        <p>This statement contains more than one account. Choose which account section you want IPÌLẸ̀ to extract and review. This prevents transactions from different bank accounts being mixed together.</p>
                        <label className="block text-sm">
                          <span className="text-muted">Statement account section</span>
                          <Select className="mt-1" value={accountSection} onChange={(event) => setAccountSection(event.target.value)}>
                            <option value="">Choose an account section</option>
                            {(result.result?.available_sections ?? []).map((section) => <option key={section} value={section}>{section}</option>)}
                          </Select>
                        </label>
                        <p className="text-xs text-muted">{result.result?.row_count ?? 0} transaction rows detected across {result.result?.section_count ?? 0} account sections. No transactions have been staged or posted yet.</p>
                        <Button type="button" disabled={pending || !file || !accountSection} onClick={() => void onContinueStatementSection()}>{pending ? "Extracting..." : "Continue to transaction review"}</Button>
                      </>
                    ) : result.status === "pending_review" ? (
                      <>
                        {result.result?.account_section ? <p className="font-medium">Statement section: {result.result.account_section}</p> : null}
                        <p>{result.result?.row_count ?? result.result?.rows?.length ?? 0} transactions parsed · {result.result?.duplicate_count_at_preview ?? 0} possible duplicates already found</p>
                        {result.result?.extraction_issues?.length ? <ul className="list-disc pl-5 text-xs text-muted">{result.result.extraction_issues.map((issue) => <li key={issue.code}>{issue.message}</li>)}</ul> : null}
                        <div className="max-h-80 space-y-2 overflow-auto">
                          {result.result?.rows?.map((row, index) => <div key={row.external_id || index} className="flex flex-wrap justify-between gap-2 border-b border-line py-2"><span>{row.date} · {row.description || row.merchant || row.type}</span><span className="font-semibold">{row.amount}</span></div>)}
                        </div>
                        <p className="text-xs text-muted">
                          These transactions are staged for review. Nothing has entered your ledger and no account balance has changed.
                        </p>
                        {result.result?.extraction?.requires_manual_review ? (
                          <div className="space-y-3 border border-line p-3">
                            <p className="font-medium">Manual reconciliation review required</p>
                            <p className="text-xs text-muted">
                              The extracted rows do not fully agree with the statement summary or balance checks. Do not proceed unless you have compared the extracted transactions with the original statement.
                            </p>
                            <label className="block text-sm">
                              <span className="text-muted">Explain why you are accepting these differences (at least 20 characters)</span>
                              <textarea
                                className="mt-1 min-h-24 w-full border border-line bg-surface px-3 py-2 text-sm"
                                value={reviewReason}
                                onChange={(event) => setReviewReason(event.target.value)}
                                maxLength={500}
                                placeholder="I compared the extracted transactions with the original statement and..."
                              />
                            </label>
                            <Button
                              type="button"
                              variant="outline"
                              disabled={pending || reviewReason.trim().length < 20 || result.result.extraction.issues.some((issue) => issue.code === "unparsed_transaction_row" || issue.code === "no_transactions")}
                              onClick={() => void onConfirmStatementReview()}
                            >
                              {pending ? "Saving review..." : "I reviewed and accept these discrepancies"}
                            </Button>
                          </div>
                        ) : null}
                        <Button
                          type="button"
                          disabled={pending || Boolean(result.result?.extraction?.requires_manual_review)}
                          onClick={() => void onCommit(result.id)}
                        >
                          {pending ? "Confirming..." : "Confirm and import transactions"}
                        </Button>
                      </>
                    ) : (
                      <div
                        role={result.error_count > 0 ? "alert" : "status"}
                        aria-live="polite"
                        className={`space-y-2 rounded-lg border p-4 ${result.error_count > 0 ? "border-warning/40 bg-warning/5" : result.created_count > 0 ? "border-success/40 bg-success/5" : "border-line bg-background"}`}
                      >
                        <p className="font-semibold">
                          {result.error_count > 0
                            ? "Import completed with issues"
                            : result.created_count > 0
                              ? "Statement successfully imported into IPÌLẸ̀"
                              : result.skipped_count > 0
                                ? "No new transactions added"
                                : "Import completed"}
                        </p>
                        {result.created_count > 0 ? (
                          <p className="text-sm">
                            {result.created_count} {result.created_count === 1 ? "transaction has" : "transactions have"} been added to your selected account and included in your IPÌLẸ̀ ledger.
                          </p>
                        ) : result.skipped_count > 0 ? (
                          <p className="text-sm">
                            {result.skipped_count} transaction{result.skipped_count === 1 ? " was" : "s were"} skipped. No new entries were added to your ledger. This can happen when the statement contains transactions already recorded in IPÌLẸ̀.
                          </p>
                        ) : (
                          <p className="text-sm">The statement has finished processing, but no transactions were added to your ledger.</p>
                        )}
                        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                          <span>Added: {result.created_count}</span>
                          <span>Skipped: {result.skipped_count}</span>
                          <span>Errors: {result.error_count}</span>
                        </div>
                        {result.filename ? <p className="text-xs text-muted">Document: {result.filename}</p> : null}
                        {result.error_count > 0 && result.result?.errors?.length ? (
                          <ul className="list-disc pl-5 text-xs text-muted">{result.result.errors.map((row) => <li key={row}>{row}</li>)}</ul>
                        ) : null}
                        {result.created_count > 0 ? <Button type="button" variant="outline" onClick={() => window.location.assign("/money/transactions")}>View imported transactions</Button> : null}
                      </div>
                    )}
                  </div>
                ) : null}
              </>
            )}
          </section>
          )}

        </div>
      </ContentContainer>
    </AppShell>
  );
}
