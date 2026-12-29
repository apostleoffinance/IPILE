"use client";

import { useEffect, useState } from "react";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { AppShell } from "@/components/shared/AppShell";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { Button } from "@/components/ui/button";
import { api, type BillingSnapshot } from "@/lib/api";

export default function BillingSettingsPage() {
  const [billing, setBilling] = useState<BillingSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      setBilling(await api.billing());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load billing details.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  async function startCheckout() {
    setBusy(true);
    setError(null);
    try {
      const checkout = await api.startBillingCheckout();
      if (!checkout.authorization_url) throw new Error("Paystack did not return a checkout URL.");
      window.location.assign(checkout.authorization_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start subscription checkout.");
      setBusy(false);
    }
  }

  async function cancelSubscription() {
    if (!window.confirm("Cancel automatic renewal for this household subscription? Access remains active until Paystack confirms the subscription is disabled.")) return;
    setBusy(true);
    setError(null);
    try {
      setBilling(await api.cancelBillingSubscription());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel subscription.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell>
      <ContentContainer className="ipile-workspace space-y-6">
        <PageHeader
          eyebrow="Settings"
          title="Billing and subscription"
          description="Manage household plan access and view verified payment history."
        />
        {error ? <ErrorState message={error} /> : null}
        {loading ? <LoadingState /> : null}
        {billing ? (
          <>
            <section className="rounded-xl border border-line bg-surface p-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted">Current plan</p>
                  <h2 className="mt-1 text-2xl font-semibold">{billing.plan_name}</h2>
                  <p className="mt-1 text-sm text-muted">Billing status: {billing.billing_status.replaceAll("_", " ")}</p>
                </div>
                <div className="text-right">
                  <p className="text-xl font-semibold"><MoneyAmount amount={billing.price_monthly} currency={billing.currency} /></p>
                  <p className="text-xs text-muted">per month</p>
                </div>
              </div>
              {billing.plan === "pilot" ? (
                <p className="mt-3 text-sm text-muted">
                  Family plan: <MoneyAmount amount={billing.plans.find((plan) => plan.id === "family")?.price_monthly ?? "15000.00"} currency={billing.plans.find((plan) => plan.id === "family")?.currency ?? "NGN"} /> per month.
                </p>
              ) : null}
              {billing.subscription ? (
                <div className="mt-4 space-y-1 border-t border-line pt-4 text-sm">
                  <p>Provider: {billing.subscription.provider}</p>
                  <p>Subscription: {billing.subscription.status.replaceAll("_", " ")}</p>
                  {billing.subscription.next_payment_date ? <p>Next payment: {new Date(billing.subscription.next_payment_date).toLocaleDateString()}</p> : null}
                  {billing.subscription.cancel_at_period_end ? <p className="text-muted">Automatic renewal has been cancelled; access remains until the current period ends.</p> : null}
                </div>
              ) : null}
              <div className="mt-5 flex flex-wrap gap-2">
                {billing.plan === "pilot" && billing.checkout_available && (
                  !billing.subscription || ["canceled", "expired"].includes(billing.subscription.status)
                ) ? (
                  <Button onClick={() => void startCheckout()} disabled={busy}>
                    {busy ? "Connecting to Paystack…" : "Upgrade to Family"}
                  </Button>
                ) : null}
                {billing.subscription && ["active", "past_due"].includes(billing.subscription.status) ? (
                  <Button variant="outline" onClick={() => void cancelSubscription()} disabled={busy}>
                    {busy ? "Processing…" : "Cancel renewal"}
                  </Button>
                ) : null}
              </div>
              {!billing.checkout_available && billing.plan === "pilot" ? (
                <p className="mt-3 text-sm text-muted">Paid checkout is not configured in this environment. Your household remains on the Pilot plan.</p>
              ) : null}
              {billing.subscription?.status === "past_due" ? (
                <p className="mt-3 text-sm text-muted">The latest renewal payment failed. Paid access is paused while Paystack retries; you can cancel renewal below or wait for a verified successful payment.</p>
              ) : null}
              <p className="mt-3 text-xs text-muted">Paid access is activated only after server-side Paystack verification. A browser redirect alone never grants entitlements.</p>
            </section>
            <section className="space-y-3">
              <h2 className="text-lg font-semibold">Recent payments</h2>
              {billing.recent_payments.length ? billing.recent_payments.map((payment) => (
                <article key={payment.reference} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-surface p-3 text-sm">
                  <div>
                    <p className="font-medium">{payment.plan} · {payment.status}</p>
                    <p className="text-xs text-muted">{payment.paid_at ? new Date(payment.paid_at).toLocaleString() : payment.reference}</p>
                  </div>
                  <MoneyAmount amount={payment.amount} currency={payment.currency} />
                </article>
              )) : <p className="text-sm text-muted">No payments have been recorded.</p>}
            </section>
          </>
        ) : null}
      </ContentContainer>
    </AppShell>
  );
}
