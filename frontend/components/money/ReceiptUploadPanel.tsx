"use client";

import { FormEvent, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import {
  approveReceipt, correctReceipt, getReceipts, previewReceipt, rejectReceipt, recordInvoicePayable,
  type Account, type ReceiptDocument,
} from "@/lib/api";

export function ReceiptUploadPanel({ accounts }: { accounts: Account[] }) {
  const [receipts, setReceipts] = useState<ReceiptDocument[]>([]);
  const [accountId, setAccountId] = useState(accounts[0]?.id ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [documentType, setDocumentType] = useState<"auto" | "receipt" | "invoice">("auto");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [corrections, setCorrections] = useState<Record<string, { merchant: string; date: string; amount: string; currency: string; document_reference: string; due_date: string }>>({});

  async function refresh() {
    const rows = await getReceipts();
    setReceipts(rows);
    setCorrections(Object.fromEntries(rows.map((row) => [row.id, {
      merchant: row.merchant ?? "", date: row.date ?? "", amount: row.amount ?? "", currency: row.currency ?? "", document_reference: row.document_reference ?? "", due_date: row.due_date ?? "",
    }])));
  }

  useEffect(() => { refresh().catch((err: Error) => setError(err.message)); }, []);

  async function onUpload(event: FormEvent) {
    event.preventDefault();
    if (!file || !accountId) return;
    setBusy(true); setError(null);
    try { await previewReceipt(accountId, file, documentType); setFile(null); await refresh(); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not process this receipt."); }
    finally { setBusy(false); }
  }

  async function onApprove(receipt: ReceiptDocument) {
    const values = corrections[receipt.id];
    setBusy(true); setError(null);
    try {
      await correctReceipt(receipt.id, { merchant: values.merchant || null, date: values.date || undefined, amount: values.amount || undefined, currency: values.currency || undefined, document_reference: values.document_reference || undefined, due_date: values.due_date || undefined });
      await approveReceipt(receipt.id); await refresh();
    } catch (err) { setError(err instanceof Error ? err.message : "Could not approve this receipt."); }
    finally { setBusy(false); }
  }

  async function onReject(id: string) {
    setBusy(true); setError(null);
    try { await rejectReceipt(id); await refresh(); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not reject this receipt."); }
    finally { setBusy(false); }
  }

  return (
    <div id="receipt-upload" className="space-y-4 border-t border-line pt-5">
      <div>
        <h3 className="font-semibold">Upload a receipt or invoice</h3>
        <p className="mt-1 text-sm text-muted">Scan a receipt to review an expense, or scan an invoice to create a due-date obligation without marking it as paid.</p>
      </div>
      {accounts.length === 0 ? <p className="text-sm text-muted">Add a shared household account before uploading a receipt.</p> : (
        <form onSubmit={onUpload} className="space-y-3">
          <label className="block text-sm"><span className="text-muted">Destination account</span>
            <Select className="mt-1" value={accountId} onChange={(event) => setAccountId(event.target.value)}>
              {accounts.map((account) => <option key={account.id} value={account.id}>{account.name} · {account.currency}</option>)}
            </Select>
          </label>
          <label className="block text-sm"><span className="text-muted">Document type</span>
            <Select className="mt-1" value={documentType} onChange={(event) => setDocumentType(event.target.value as "auto" | "receipt" | "invoice")}>
              <option value="auto">Detect automatically</option><option value="receipt">Receipt</option><option value="invoice">Invoice</option>
            </Select>
          </label>
          <label className="block text-sm"><span className="text-muted">Receipt or invoice image/PDF · max 10 MB</span>
            <input className="mt-1 block w-full rounded-lg border border-line bg-surface p-3 text-sm" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          </label>
          <p className="text-xs text-muted">JPEG, PNG, WebP and PDF are supported. Files are processed in memory and are not retained.</p>
          <Button type="submit" disabled={busy || !file || !accountId}>{busy ? "Scanning..." : "Scan receipt"}</Button>
        </form>
      )}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {receipts.length ? <div className="space-y-3">
        <h4 className="text-sm font-medium">Receipt review</h4>
        {receipts.map((receipt) => {
          const values = corrections[receipt.id] ?? { merchant: "", date: "", amount: "", currency: "", document_reference: "", due_date: "" };
          const pending = receipt.status === "pending_review";
          return <article key={receipt.id} className="space-y-3 rounded-xl border border-line p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-medium">{receipt.filename || "Financial document"} · {receipt.document_type}</p>
              <span className="text-xs text-muted">{receipt.status.replaceAll("_", " ")} · {Math.round((receipt.extracted.overall_confidence ?? 0) * 100)}% confidence</span>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {(["merchant", "date", "amount", "currency", "document_reference", "due_date"] as const).map((field) => <label key={field} className="text-sm capitalize">{field}
                <input type={field === "date" || field === "due_date" ? "date" : "text"} inputMode={field === "amount" ? "decimal" : undefined} disabled={!pending} className="mt-1 w-full rounded-md border border-line bg-canvas px-3 py-2" value={values[field]} onChange={(event) => setCorrections((current) => ({ ...current, [receipt.id]: { ...values, [field]: field === "currency" ? event.target.value.toUpperCase() : event.target.value } }))} />
              </label>)}
            </div>
            {receipt.extracted.warnings?.length ? <ul className="list-disc pl-5 text-xs text-muted">{receipt.extracted.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul> : null}
            {pending ? <div className="flex flex-wrap gap-2">
              {receipt.document_type === "invoice" ? <Button type="button" size="sm" disabled={busy} onClick={async () => { const values = corrections[receipt.id]; setBusy(true); setError(null); try { await correctReceipt(receipt.id, { merchant: values.merchant || null, amount: values.amount || undefined, currency: values.currency || undefined, document_reference: values.document_reference || undefined, due_date: values.due_date || undefined }); await recordInvoicePayable(receipt.id); await refresh(); } catch (err) { setError(err instanceof Error ? err.message : "Could not record invoice payable."); } finally { setBusy(false); } }}>Record payable</Button> : <Button type="button" size="sm" disabled={busy} onClick={() => void onApprove(receipt)}>Confirm expense</Button>}
              <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void onReject(receipt.id)}>Reject</Button>
            </div> : receipt.transaction_id ? <p className="text-xs text-muted">Linked transaction: {receipt.transaction_id}</p> : receipt.obligation_id ? <p className="text-xs text-muted">Linked payable: {receipt.obligation_id}</p> : null}
          </article>;
        })}
      </div> : <p className="text-xs text-muted">No receipts uploaded yet.</p>}
    </div>
  );
}
