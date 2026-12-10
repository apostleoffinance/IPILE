import Link from "next/link";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { AppShell } from "@/components/shared/AppShell";

const areas = [
  { href: "/family/members", number: "01", title: "Household members", description: "Manage household members and access.", meta: "People & permissions" },
  { href: "/family/contributions", number: "02", title: "Contributions", description: "Set and track household contributions.", meta: "Agreements & records" },
  { href: "/family/giving", number: "03", title: "Giving", description: "Manage giving policies and records.", meta: "Policies & approvals" },
];

export default function FamilyPage() {
  return (
    <AppShell>
      <ContentContainer>
        <div className="ipile-workspace ipile-family-workspace">
          <PageHeader eyebrow="Household" title="Family" description="Members, contributions and giving." />
          <div className="ipile-workspace-grid">
            {areas.map((area) => (
              <Link key={area.href} href={area.href} className="ipile-workspace-card">
                <span className="ipile-workspace-card-number">{area.number}</span>
                <span className="ipile-workspace-card-meta">{area.meta}</span>
                <h2>{area.title}</h2>
                <p>{area.description}</p>
              </Link>
            ))}
          </div>
        </div>
      </ContentContainer>
    </AppShell>
  );
}
