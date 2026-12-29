"use client";

import { useEffect, useState } from "react";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { AppShell } from "@/components/shared/AppShell";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { api, type BillingCheckout } from "@/lib/api";

export default function BillingCallbackPage() {
  const [payment, setPayment] = useState<BillingCheckout | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const reference = new URLSearchParams(window.location.search).get("reference");
    if (!reference) {
      setError("Paystack did not return a payment reference. No paid access has been activated.");
      setLoading(false);
      return;
    }
    api.verifyBillingPayment(reference)
      .then(setPayment)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell>
      <ContentContainer className="ipile-workspace space-y-5">
        <PageHeader eyebrow="Billing" title="Payment confirmation" description="IPÌLẸ̀ verifies payment directly with Paystack before changing your household plan." />
        {loading ? <LoadingState /> : null}
        {error ? <ErrorState message={error} /> : null}
        {payment ? (
          <section className="space-y-2 rounded-xl border border-line bg-surface p-5">
            <h2 className="text-lg font-semibold">{payment.status === "success" ? "Payment verified" : "Payment not yet confirmed"}</h2>
            <p className="text-sm">Reference: {payment.reference}</p>
            <p className="text-sm">Status: {payment.status}</p>
            <p className="text-sm">Amount: {payment.currency} {payment.amount}</p>
            <a className="mt-3 inline-block text-sm underline" href="/settings/billing">Return to billing settings</a>
          </section>
        ) : null}
      </ContentContainer>
    </AppShell>
  );
}
