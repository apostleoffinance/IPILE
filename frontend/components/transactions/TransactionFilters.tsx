import { useState, type FormEvent } from "react";
import type { Account } from "@/lib/api";

export function TransactionFilters({
  accounts,
  type,
  accountId,
  dateFrom,
  dateTo,
  onType,
  onAccount,
  onDateFrom,
  onDateTo,
  onSearch,
}: {
  accounts: Account[];
  type: string;
  accountId: string;
  dateFrom: string;
  dateTo: string;
  onType: (value: string) => void;
  onAccount: (value: string) => void;
  onDateFrom: (value: string) => void;
  onDateTo: (value: string) => void;
  onSearch: (value: string) => void;
}) {
  const [searchInput, setSearchInput] = useState("");

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSearch(searchInput);
  }

  function clearFilters() {
    setSearchInput("");
    onSearch("");
    onType("");
    onAccount("");
    onDateFrom("");
    onDateTo("");
  }

  return (
    <div className="mb-4 grid gap-3">
      <form onSubmit={submitSearch} className="flex flex-wrap gap-2">
        <input
          aria-label="Search transactions"
          placeholder="Search description, merchant, account, amount…"
          className="min-w-[240px] flex-1 rounded-md border border-line bg-surface px-3 py-2 text-sm"
          value={searchInput}
          onChange={(event) => setSearchInput(event.target.value)}
        />
        <button type="submit" className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-white hover:opacity-90">
          Search
        </button>
      </form>
      <div className="flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-xs text-muted">
          Type
          <select
            aria-label="Filter by transaction type"
            className="min-w-[120px] rounded-md border border-line bg-surface px-3 py-2 text-sm text-foreground"
            value={type}
            onChange={(event) => onType(event.target.value)}
          >
            <option value="">All types</option>
            <option value="income">Income</option>
            <option value="expense">Expense</option>
            <option value="transfer">Transfer</option>
            <option value="giving">Giving</option>
          </select>
        </label>
        <label className="grid gap-1 text-xs text-muted">
          Account
          <select
            aria-label="Filter by account"
            className="min-w-[140px] rounded-md border border-line bg-surface px-3 py-2 text-sm text-foreground"
            value={accountId}
            onChange={(event) => onAccount(event.target.value)}
          >
            <option value="">All accounts</option>
            {accounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-xs text-muted">
          From
          <input
            aria-label="Start date"
            type="date"
            className="rounded-md border border-line bg-surface px-3 py-2 text-sm text-foreground"
            value={dateFrom}
            max={dateTo || undefined}
            onChange={(event) => onDateFrom(event.target.value)}
          />
        </label>
        <label className="grid gap-1 text-xs text-muted">
          To
          <input
            aria-label="End date"
            type="date"
            className="rounded-md border border-line bg-surface px-3 py-2 text-sm text-foreground"
            value={dateTo}
            min={dateFrom || undefined}
            onChange={(event) => onDateTo(event.target.value)}
          />
        </label>
        <button type="button" onClick={clearFilters} className="rounded-md border border-line px-3 py-2 text-sm text-muted hover:text-foreground">
          Clear filters
        </button>
      </div>
    </div>
  );
}
