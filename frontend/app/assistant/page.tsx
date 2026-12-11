import { AppShell } from "@/components/shared/AppShell";
import { AssistantWorkspace } from "@/components/assistant/AssistantWorkspace";

export const metadata = {
  title: "Ask IPÌLẸ̀ | IPÌLẸ̀",
  description: "A household-scoped, read-only financial assistant.",
};

export default function AssistantPage() {
  return (
    <AppShell>
      <AssistantWorkspace />
    </AppShell>
  );
}
