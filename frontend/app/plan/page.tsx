"use client";

import Link from "next/link";
import { AppShell } from "@/components/shared/AppShell";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";

const areas = [
  { href: "/plan/budget", title: "Budgets", detail: "Set spending limits by category or member.", label: "Spending guardrails" },
  { href: "/plan/obligations", title: "Obligations", detail: "Track bills and due dates.", label: "Commitments" },
  { href: "/plan/funds", title: "Funds", detail: "Build reserves for planned needs.", label: "Reserves" },
  { href: "/plan/recurring", title: "Recurring", detail: "Manage repeating transactions.", label: "Repeat activity" },
  { href: "/plan/allocation", title: "Allocation", detail: "Set rules for incoming income.", label: "Distribution rules" },
];

export default function PlanWorkspacePage() {
  return <AppShell><ContentContainer className="ipile-workspace ipile-plan-workspace">
    <PageHeader eyebrow="Household planning" title="Plan" description="Budgets, commitments and allocations." />
    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {areas.map((area) => <Link key={area.href} href={area.href} className="group flex min-h-44 cursor-pointer flex-col justify-between rounded-xl border border-line bg-surface p-5 transition hover:-translate-y-0.5 hover:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2">
        <div><p className="text-[10px] font-semibold uppercase tracking-[.16em] text-muted">{area.label}</p><h2 className="mt-3 text-xl font-medium tracking-tight">{area.title}</h2><p className="mt-2 max-w-sm text-sm leading-relaxed text-muted">{area.detail}</p></div>
      </Link>)}
    </section>
  </ContentContainer></AppShell>;
}
