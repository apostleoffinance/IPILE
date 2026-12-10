"use client";

import Link from "next/link";
import { AppShell } from "@/components/shared/AppShell";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";

const areas = [
  { href: "/money/transactions", title: "Transactions", detail: "View and organise money in and out.", label: "Ledger" },
  { href: "/money/accounts", title: "Accounts", detail: "See balances across your accounts.", label: "Balances" },
  { href: "/money/income", title: "Income", detail: "Manage income sources and receipts.", label: "Inflow" },
  { href: "/money/cash-flow", title: "Cash flow", detail: "Track money coming in and going out.", label: "Movement" },
  { href: "/money/import", title: "Reconciliation & Banks", detail: "Connect accounts and reconcile transactions.", label: "Banking" },
];

export default function MoneyWorkspacePage() {
  return <AppShell><ContentContainer className="ipile-workspace ipile-money-workspace">
    <PageHeader eyebrow="Household finances" title="Money" description="Accounts, income and cash flow." />
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {areas.map((area) => <Link key={area.href} href={area.href} className="group flex min-h-44 cursor-pointer flex-col justify-between rounded-xl border border-line bg-surface p-5 transition hover:-translate-y-0.5 hover:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2">
        <div><p className="text-[10px] font-semibold uppercase tracking-[.16em] text-muted">{area.label}</p><h2 className="mt-3 text-xl font-medium tracking-tight">{area.title}</h2><p className="mt-2 max-w-sm text-sm leading-relaxed text-muted">{area.detail}</p></div>
      </Link>)}
    </section>
  </ContentContainer></AppShell>;
}
