"use client";

import { FormEvent, useEffect, useState } from "react";
import { DecisionCard } from "@/components/financial/DecisionCard";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { MoneyChange } from "@/components/financial/MoneyChange";
import { ContentContainer } from "@/components/layouts/ContentContainer";
import { PageHeader } from "@/components/layouts/PageHeader";
import { SectionHeader } from "@/components/layouts/SectionHeader";
import { AppShell } from "@/components/shared/AppShell";
import { ErrorState } from "@/components/shared/ErrorState";
import { LoadingState } from "@/components/shared/LoadingState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useHouseholdCurrency } from "@/hooks/useHouseholdCurrency";
import { api, runSimulation, type Category, type Obligation, type SimulationRun } from "@/lib/api";

export default function SimulatePage() {
  const currency = useHouseholdCurrency();
  const [obligations, setObligations] = useState<Obligation[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [expenseCategoryId, setExpenseCategoryId] = useState("");
  const [expenseCategoryRate, setExpenseCategoryRate] = useState("0.10");
  const [shockMonth, setShockMonth] = useState("1");
  const [incomeRate, setIncomeRate] = useState("0");
  const [contributionRate, setContributionRate] = useState("0");
  const [incomeGrowth, setIncomeGrowth] = useState("0.05");
  const [expenseInflation, setExpenseInflation] = useState("0.08");
  const [investmentReturn, setInvestmentReturn] = useState("0.07");
  const [debtStrategy, setDebtStrategy] = useState<"avalanche" | "snowball">("avalanche");
  const [debtExtraPayment, setDebtExtraPayment] = useState("0.00");
  const [unexpected, setUnexpected] = useState("");
  const [feeRate, setFeeRate] = useState("0");
  const [feeId, setFeeId] = useState("");
  const [horizon, setHorizon] = useState("120");
  const [result, setResult] = useState<SimulationRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    Promise.all([api.obligations(), api.categories()])
      .then(([rows, categoryRows]) => {
        setObligations(rows);
        setCategories(categoryRows.filter((row) => row.kind === "expense"));
        const university = rows.find((row) => row.frequency === "quarterly") ?? rows[0];
        if (university) setFeeId(university.id);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const obligation_deltas: Record<string, string> = {};
      const expense_category_deltas: Record<string, string> = {};
      if (feeId) obligation_deltas[feeId] = feeRate;
      if (expenseCategoryId) expense_category_deltas[expenseCategoryId] = expenseCategoryRate;
      setResult(
        await runSimulation({
          name: "What if",
          income_change_rate: incomeRate,
          contribution_change_rate: contributionRate,
          annual_income_growth_rate: incomeGrowth,
          annual_expense_inflation_rate: expenseInflation,
          annual_investment_return_rate: investmentReturn,
          debt_strategy: debtStrategy,
          debt_extra_payment: debtExtraPayment,
          unexpected_expense: unexpected || undefined,
          unexpected_expense_month: Number(shockMonth),
          expense_category_deltas,
          obligation_deltas,
          horizon_months: Number(horizon),
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <AppShell>
      <ContentContainer>
        <PageHeader
          eyebrow="Intelligence"
          title="Simulator"
          description="Explore how income, living costs, obligations and investment assumptions could shape your household finances over the next ten years. Scenarios never change live balances."
        />
        <SectionHeader title="Scenario" description="Rates are entered as decimals: 0.05 means 5%. The starting growth, inflation and return values are editable assumptions, not forecasts." />
        <form onSubmit={onSubmit} className="grid gap-4 border border-line bg-surface p-5 md:grid-cols-2">
          <div>
            <Label htmlFor="sim-income">Immediate income change (e.g. -0.20 = -20%)</Label>
            <Input
              id="sim-income"
              className="mt-1"
              value={incomeRate}
              onChange={(event) => setIncomeRate(event.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="sim-contribution-rate">Contribution change rate</Label>
            <Input
              id="sim-contribution-rate"
              className="mt-1"
              value={contributionRate}
              onChange={(event) => setContributionRate(event.target.value)}
            />
            <p className="mt-1 text-xs text-muted">Use recurring agreements not already counted in expected income sources. One-off contributions are included only when due this period.</p>
          </div>
          <div>
            <Label htmlFor="sim-debt-strategy">Debt payoff strategy</Label>
            <Select
              id="sim-debt-strategy"
              className="mt-1"
              value={debtStrategy}
              onChange={(event) => setDebtStrategy(event.target.value as "avalanche" | "snowball")}
            >
              <option value="avalanche">Avalanche (highest interest first)</option>
              <option value="snowball">Snowball (smallest balance first)</option>
            </Select>
          </div>
          <div>
            <Label htmlFor="sim-debt-extra">Extra monthly debt payment</Label>
            <Input
              id="sim-debt-extra"
              className="mt-1 tabular"
              value={debtExtraPayment}
              onChange={(event) => setDebtExtraPayment(event.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="sim-unexpected">Unexpected expense</Label>
            <Input
              id="sim-unexpected"
              className="mt-1 tabular"
              value={unexpected}
              onChange={(event) => setUnexpected(event.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="sim-shock-month">One-off expense occurs in month</Label>
            <Input id="sim-shock-month" className="mt-1" type="number" min="1" max={horizon} value={shockMonth} onChange={(event) => setShockMonth(event.target.value)} />
          </div>
          <div>
            <Label htmlFor="sim-expense-category">Expense category to stress-test</Label>
            <Select id="sim-expense-category" className="mt-1" value={expenseCategoryId} onChange={(event) => setExpenseCategoryId(event.target.value)}>
              <option value="">No category change</option>
              {categories.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
            </Select>
          </div>
          <div>
            <Label htmlFor="sim-expense-category-rate">Selected category change (e.g. 0.10 = +10%)</Label>
            <Input id="sim-expense-category-rate" className="mt-1" value={expenseCategoryRate} onChange={(event) => setExpenseCategoryRate(event.target.value)} />
          </div>
          <div>
            <Label htmlFor="sim-obligation">Obligation</Label>
            <Select
              id="sim-obligation"
              className="mt-1"
              value={feeId}
              onChange={(event) => setFeeId(event.target.value)}
            >
              {obligations.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <Label htmlFor="sim-fee">Obligation change (e.g. 0.15 = +15%)</Label>
            <Input
              id="sim-fee"
              className="mt-1"
              value={feeRate}
              onChange={(event) => setFeeRate(event.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="sim-income-growth">Annual income growth (e.g. 0.05 = 5%)</Label>
            <Input id="sim-income-growth" className="mt-1" value={incomeGrowth} onChange={(event) => setIncomeGrowth(event.target.value)} />
          </div>
          <div>
            <Label htmlFor="sim-expense-inflation">Annual expense inflation (e.g. 0.08 = 8%)</Label>
            <Input id="sim-expense-inflation" className="mt-1" value={expenseInflation} onChange={(event) => setExpenseInflation(event.target.value)} />
          </div>
          <div>
            <Label htmlFor="sim-investment-return">Annual investment return assumption (e.g. 0.07 = 7%)</Label>
            <Input id="sim-investment-return" className="mt-1" value={investmentReturn} onChange={(event) => setInvestmentReturn(event.target.value)} />
          </div>
          <div>
            <Label htmlFor="sim-horizon">Projection horizon</Label>
            <Select id="sim-horizon" className="mt-1" value={horizon} onChange={(event) => { setHorizon(event.target.value); setShockMonth((current) => String(Math.min(Number(current), Number(event.target.value)))); }}>
              <option value="12">1 year</option>
              <option value="36">3 years</option>
              <option value="60">5 years</option>
              <option value="120">10 years</option>
            </Select>
          </div>
          <div className="flex items-end">
            <Button type="submit" disabled={pending}>
              {pending ? "Running..." : "Run simulation"}
            </Button>
          </div>
        </form>
        {error ? <ErrorState message={error} /> : null}
        {pending && !result ? <LoadingState /> : null}
        {result ? (
          <section className="space-y-6">
            <SectionHeader title="Scenario outcome" description={result.name} />
            <div className="grid gap-3 md:grid-cols-3">
              <div className="border border-line bg-surface p-4">
                <p className="text-xs uppercase tracking-wide text-muted">Projected net worth</p>
                <p className="mt-2 text-xl"><MoneyAmount amount={result.summary.net_worth} currency={currency ?? "NGN"} /></p>
                <p className="mt-1 text-xs text-muted">Baseline: <MoneyAmount amount={result.baseline_summary.net_worth} currency={currency ?? "NGN"} /></p>
              </div>
              <div className="border border-line bg-surface p-4">
                <p className="text-xs uppercase tracking-wide text-muted">Scenario cash</p>
                <p className="mt-2 text-xl"><MoneyAmount amount={result.summary.cash} currency={currency ?? "NGN"} /></p>
                <p className="mt-1 text-xs text-muted">Baseline: <MoneyAmount amount={result.baseline_summary.cash} currency={currency ?? "NGN"} /></p>
              </div>
              <div className="border border-line bg-surface p-4">
                <p className="text-xs uppercase tracking-wide text-muted">Scenario investments</p>
                <p className="mt-2 text-xl"><MoneyAmount amount={result.summary.investments} currency={currency ?? "NGN"} /></p>
                <p className="mt-1 text-xs text-muted">Baseline: <MoneyAmount amount={result.baseline_summary.investments} currency={currency ?? "NGN"} /></p>
              </div>
              <Status label="Cash flow" value={result.summary.cash_flow} />
              <Status label="Obligations" value={result.summary.obligations} />
              <Status label="Emergency" value={result.summary.emergency_fund} />
              <Status label="Investments" value={result.summary.investments_status} />
              <Status label="Safe to Spend" value={result.summary.safe_to_spend} />
              <div className="border border-line bg-surface p-4">
                <p className="text-xs uppercase tracking-wide text-muted">Net worth delta</p>
                <p className="mt-2">
                  <MoneyChange amount={result.summary.net_worth_delta} currency={currency ?? "NGN"} />
                </p>
              </div>
            </div>
            {(result.summary.cash_flow === "critical" ||
              result.summary.obligations === "unfunded" ||
              result.summary.safe_to_spend === "critical") && (
              <DecisionCard
                title="This scenario stresses the household"
                body="Review obligations and Safe to Spend before acting on a similar change in real life."
                href="/overview"
                severity="warning"
              />
            )}
            <SectionHeader title="Year-by-year projection" description="Year-end checkpoints from the monthly simulation. Values are nominal and depend on the assumptions above." />
            <div className="space-y-2">
              {result.months.filter((row) => row.month_index % 12 === 0 || row.month_index === result.months.length).map((row) => {
                const baselineRow = result.baseline_months.find((item) => item.month_index === row.month_index);
                return (
                <div
                  key={row.month_index}
                  className="flex flex-wrap justify-between gap-2 border border-line bg-surface px-4 py-3 text-sm"
                >
                  <span>Year {Math.ceil(row.month_index / 12)}</span>
                  <span className="tabular">
                    Net worth <MoneyAmount amount={row.net_worth} currency={currency ?? "NGN"} /> (baseline {baselineRow ? <MoneyAmount amount={baselineRow.net_worth} currency={currency ?? "NGN"} /> : "—"}) · Cash <MoneyAmount amount={row.cash} currency={currency ?? "NGN"} /> (baseline {baselineRow ? <MoneyAmount amount={baselineRow.cash} currency={currency ?? "NGN"} /> : "—"}) · Investments <MoneyAmount amount={row.investments} currency={currency ?? "NGN"} /> (baseline {baselineRow ? <MoneyAmount amount={baselineRow.investments} currency={currency ?? "NGN"} /> : "—"}) · Income <MoneyAmount amount={row.income} currency={currency ?? "NGN"} /> (contributions{" "}
                    <MoneyAmount amount={row.contributions} currency={currency ?? "NGN"} />) · debt{" "}
                    <MoneyAmount amount={row.debt_payments} currency={currency ?? "NGN"} /> (interest{" "}
                    <MoneyAmount amount={row.debt_interest} currency={currency ?? "NGN"} />) · surplus{" "}
                    <MoneyAmount amount={row.surplus} currency={currency ?? "NGN"} /> · {row.cash_flow}
                  </span>
                </div>
                );
              })}
            </div>
            <p className="text-xs text-muted">Illustrative projection, not a guarantee or investment return forecast. Actual outcomes will differ as income, prices, obligations, taxes, fees and market returns change. Investment returns are assumptions, not promises. All scenario calculations use a copy of the household baseline; live balances are not modified.</p>
          </section>
        ) : null}
      </ContentContainer>
    </AppShell>
  );
}

function Status({ label, value }: { label: string; value: string }) {
  const tone =
    value === "critical" || value === "unfunded" || value === "paused"
      ? "text-critical"
      : value === "warning" || value === "at risk" || value === "reduced"
        ? "text-warning"
        : "text-healthy";
  return (
    <div className="border border-line bg-surface p-4">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className={`mt-2 capitalize ${tone}`}>{value.replaceAll("_", " ")}</p>
    </div>
  );
}
