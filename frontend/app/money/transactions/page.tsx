"use client";

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { SectionHeader } from "@/components/layouts/SectionHeader";
import { AppShell } from "@/components/shared/AppShell";
import { ConfirmationDialog } from "@/components/shared/ConfirmationDialog";
import { EmptyState } from "@/components/shared/EmptyState";
import { ErrorState } from "@/components/shared/ErrorState";
import { TransactionFilters } from "@/components/transactions/TransactionFilters";
import { TransactionForm, type TransactionDraft } from "@/components/transactions/TransactionForm";
import { TransactionTable } from "@/components/transactions/TransactionTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { api, type Account, type Category, type Member, type Transaction } from "@/lib/api";

export default function TransactionsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [currentMember, setCurrentMember] = useState<Member | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [type, setType] = useState("");
  const [accountId, setAccountId] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const createLock = useRef(false);
  const createRequest = useRef<{ fingerprint: string; key: string } | null>(null);
  const [voidId, setVoidId] = useState<string | null>(null);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [editingTransaction, setEditingTransaction] = useState<Transaction | null>(null);
  const [editDate, setEditDate] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editMerchant, setEditMerchant] = useState("");
  const [editCategoryId, setEditCategoryId] = useState("");
  const [editMemberId, setEditMemberId] = useState("");

  async function refresh() {
    const params = new URLSearchParams();
    if (type) params.set("type", type);
    if (accountId) params.set("account_id", accountId);
    const query = params.toString() ? `?${params.toString()}` : "";
    const [nextAccounts, nextCategories, nextMembers, me, nextTransactions] = await Promise.all([
      api.accounts(),
      api.categories(),
      api.members(),
      api.currentMember(),
      api.transactions(query),
    ]);
    setAccounts(nextAccounts);
    setCategories(nextCategories);
    setCurrentMember(me);
    setMembers(me.role === "member" ? nextMembers.filter((member) => member.id === me.id) : nextMembers);
    setTransactions(nextTransactions);
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, [type, accountId]);

  const filteredCategories = useMemo(
    () => categories.filter((category) => category.kind !== "system"),
    [categories],
  );

  const visibleTransactions = useMemo(() => {
    const accountNames = new Map(accounts.map((account) => [account.id, account.name]));
    const query = searchTerm.trim().toLocaleLowerCase();
    return transactions.filter((transaction) => {
      if (dateFrom && transaction.date < dateFrom) return false;
      if (dateTo && transaction.date > dateTo) return false;
      if (!query) return true;
      const searchable = [
        transaction.description,
        transaction.merchant,
        accountNames.get(transaction.account_id),
        transaction.date,
        transaction.type,
        transaction.amount,
        transaction.currency,
      ].filter(Boolean).join(" ").toLocaleLowerCase();
      return searchable.includes(query);
    });
  }, [transactions, accounts, searchTerm, dateFrom, dateTo]);

  function startEdit(transaction: Transaction) {
    setEditingTransaction(transaction);
    setEditDate(transaction.date);
    setEditDescription(transaction.description ?? "");
    setEditMerchant(transaction.merchant ?? "");
    setEditCategoryId(transaction.category_id ?? "");
    setEditMemberId(transaction.member_id ?? "");
  }

  async function onUpdateTransaction(event: FormEvent) {
    event.preventDefault();
    if (!editingTransaction) return;
    setPending(true);
    setError(null);
    try {
      await api.updateTransaction(editingTransaction.id, {
        date: editDate,
        description: editDescription || null,
        merchant: editMerchant || null,
        category_id: editCategoryId || null,
        member_id: editMemberId || null,
      });
      setEditingTransaction(null);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update transaction.");
    } finally {
      setPending(false);
    }
  }

  async function onSubmit(draft: TransactionDraft) {
    if (createLock.current) return;
    const fingerprint = JSON.stringify(draft);
    if (!createRequest.current) {
      try {
        const saved = sessionStorage.getItem("ipile:transaction-idempotency");
        if (saved) createRequest.current = JSON.parse(saved) as { fingerprint: string; key: string };
      } catch {
        createRequest.current = null;
      }
    }
    if (!createRequest.current || createRequest.current.fingerprint !== fingerprint) {
      createRequest.current = { fingerprint, key: crypto.randomUUID() };
    }
    const idempotencyKey = createRequest.current.key;
    try {
      sessionStorage.setItem("ipile:transaction-idempotency", JSON.stringify(createRequest.current));
    } catch {
      // The in-memory key still protects retries while this page remains open.
    }
    createLock.current = true;
    setPending(true);
    setError(null);
    try {
      await api.createTransaction(draft, idempotencyKey);
      createRequest.current = null;
      try {
        sessionStorage.removeItem("ipile:transaction-idempotency");
      } catch {
        // The completed server response is authoritative if storage is unavailable.
      }
      try {
        await refresh();
      } catch {
        setError("Your transaction was saved, but the activity list could not refresh.");
      }
    } catch (err) {
      // Reuse the same key if the user retries the exact same financial entry.
      setError(err instanceof Error ? err.message : "Could not save.");
    } finally {
      createLock.current = false;
      setPending(false);
    }
  }

  return (
    <AppShell>
      <ContentContainer className="ipile-workspace ipile-money-workspace">
        <PageHeader
          eyebrow="Money"
          title="Transactions"
          description="What moved? Record income, spending, transfers, and giving."
        />
        {error ? <ErrorState message={error} /> : null}
        {accounts.length === 0 ? (
          <EmptyState
            title="Let's find your money"
            body="Add your first bank, cash, or savings account so IPÌLẸ̀ can calculate your household's real financial position."
            actionLabel="+ Add account"
            actionHref="/money/accounts"
          />
        ) : currentMember && ["owner", "partner", "member"].includes(currentMember.role) ? (
          <>
            <SectionHeader title="Record" description="Validated before it hits balances." />
            <TransactionForm
              accounts={accounts}
              categories={filteredCategories}
              members={members}
              onSubmit={onSubmit}
              pending={pending}
            />
          </>
        ) : null}
        {editingTransaction ? (
          <form onSubmit={onUpdateTransaction} className="mb-5 grid gap-3 border border-line bg-surface p-4 md:grid-cols-2">
            <div className="md:col-span-2 font-semibold">Edit transaction</div>
            <div>
              <Label htmlFor="edit-tx-date">Date</Label>
              <Input id="edit-tx-date" className="mt-1" type="date" value={editDate} onChange={(event) => setEditDate(event.target.value)} required />
            </div>
            <div>
              <Label htmlFor="edit-tx-merchant">Merchant</Label>
              <Input id="edit-tx-merchant" className="mt-1" value={editMerchant} onChange={(event) => setEditMerchant(event.target.value)} />
            </div>
            <div>
              <Label htmlFor="edit-tx-description">Description</Label>
              <Input id="edit-tx-description" className="mt-1" value={editDescription} onChange={(event) => setEditDescription(event.target.value)} />
            </div>
            <div>
              <Label htmlFor="edit-tx-category">Category</Label>
              <Select id="edit-tx-category" className="mt-1" value={editCategoryId} onChange={(event) => setEditCategoryId(event.target.value)}>
                <option value="">No category</option>
                {filteredCategories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
              </Select>
            </div>
            {currentMember && ["owner", "partner"].includes(currentMember.role) ? (
              <div>
                <Label htmlFor="edit-tx-member">Member attribution</Label>
                <Select id="edit-tx-member" className="mt-1" value={editMemberId} onChange={(event) => setEditMemberId(event.target.value)}>
                  <option value="">Household</option>
                  {members.map((member) => <option key={member.id} value={member.id}>{member.display_name}</option>)}
                </Select>
              </div>
            ) : null}
            <div className="flex items-end gap-2">
              <Button type="submit" disabled={pending}>Save changes</Button>
              <Button type="button" variant="ghost" onClick={() => setEditingTransaction(null)}>Cancel</Button>
            </div>
          </form>
        ) : null}
        <SectionHeader title="Activity" />
        <TransactionFilters
          accounts={accounts}
          type={type}
          accountId={accountId}
          onType={setType}
          onAccount={setAccountId}
          dateFrom={dateFrom}
          dateTo={dateTo}
          onDateFrom={setDateFrom}
          onDateTo={setDateTo}
          onSearch={setSearchTerm}
        />
        {visibleTransactions.length === 0 ? (
          <EmptyState
            title={transactions.length === 0 ? "No transactions" : "No matching transactions"}
            body={transactions.length === 0 ? "Record income, spending, or a transfer." : "Try another search term or adjust your filters."}
          />
        ) : (
          <TransactionTable
            transactions={visibleTransactions}
            accounts={accounts}
            onVoid={currentMember && ["owner", "partner"].includes(currentMember.role) ? setVoidId : undefined}
            onDelete={currentMember && ["owner", "partner", "member"].includes(currentMember.role) ? setDeleteId : undefined}
            onEdit={currentMember && ["owner", "partner", "member"].includes(currentMember.role) ? startEdit : undefined}
            canEdit={(transaction) =>
              !currentMember ||
              ["owner", "partner"].includes(currentMember.role) ||
              (currentMember.role === "member" && transaction.member_id === currentMember.id)
            }
            canDelete={(transaction) =>
              !currentMember ||
              ["owner", "partner"].includes(currentMember.role) ||
              (currentMember.role === "member" && transaction.member_id === currentMember.id)
            }
          />
        )}
      </ContentContainer>
      {deleteId ? (
        <ConfirmationDialog
          title="Delete this transaction?"
          body="This removes the transaction from your active records and reverses its effect on account balances. The action is recorded in the audit trail."
          confirmLabel="Delete transaction"
          onClose={() => setDeleteId(null)}
          onConfirm={async () => {
            try {
              await api.deleteTransaction(deleteId);
              setDeleteId(null);
              await refresh();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Could not delete transaction.");
            }
          }}
        />
      ) : null}
      {voidId ? (
        <ConfirmationDialog
          title="Void this transaction?"
          body="Balances will reverse. The row stays as voided."
          confirmLabel="Void"
          onClose={() => setVoidId(null)}
          onConfirm={async () => {
            try {
              await api.voidTransaction(voidId);
              setVoidId(null);
              await refresh();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Could not void.");
            }
          }}
        />
      ) : null}
    </AppShell>
  );
}
