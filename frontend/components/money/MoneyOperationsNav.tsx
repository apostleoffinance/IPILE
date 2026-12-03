"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const views = [
  { href: "/money/import", label: "Bank alerts & statements", matches: ["/money/import"] },
  { href: "/money/reconciliation", label: "Bank connections & matching", matches: ["/money/reconciliation"] },
  { href: "/money/receipts", label: "Receipts", matches: ["/money/receipts"] },
];

export function MoneyOperationsNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Reconciliation and bank tools" className="mb-6 flex flex-wrap gap-2 border-b border-line pb-3">
      {views.map((view) => {
        const active = view.matches.some((path) => pathname === path || pathname.startsWith(path + "/"));
        return (
          <Link
            key={view.href}
            href={view.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "rounded-full border px-3 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2",
              active ? "border-accent bg-subtle font-medium text-accent" : "border-line text-muted hover:border-accent/50 hover:text-ink",
            )}
          >
            {view.label}
          </Link>
        );
      })}
    </nav>
  );
}
