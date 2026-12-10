"use client";

import { useMemo, useState, type ReactNode } from "react";
import type { EChartsOption } from "echarts";
import { DecisionCard } from "@/components/financial/DecisionCard";
import { MoneyAmount } from "@/components/financial/MoneyAmount";
import { MoneyChange } from "@/components/financial/MoneyChange";
import { ChartShell, useChartPalette } from "@/components/charts/ChartShell";
import { Button } from "@/components/ui/button";
import type { SimulationMonth, SimulationRun } from "@/lib/api";

type Period = "monthly" | "yearly";
type Comparison = "compare" | "scenario" | "baseline";
type Point = { label: string; scenario: SimulationMonth; baseline: SimulationMonth };

function lastOf<T>(values: T[]): T | undefined { return values[values.length - 1]; }

function amount(value: string | number) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function money(value: number, currency: string) {
  return new Intl.NumberFormat("en-NG", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
    notation: Math.abs(value) >= 10_000_000 ? "compact" : "standard",
  }).format(value);
}

function checkpoints(result: SimulationRun): Point[] {
  const baseline = new Map(result.baseline_months.map((row) => [row.month_index, row]));
  return result.months
    .filter((row) => row.month_index % 12 === 0 || row.month_index === result.months.length)
    .map((row) => ({
      label: `Year ${Math.ceil(row.month_index / 12)}`,
      scenario: row,
      baseline: baseline.get(row.month_index) ?? lastOf(result.baseline_months) ?? row,
    }));
}

function aggregateYear(rows: SimulationMonth[], label: string) {
  const last = rows[rows.length - 1];
  const sum = (key: "income" | "expenses" | "surplus" | "contributions" | "debt_payments" | "debt_interest") =>
    rows.reduce((total, row) => total + amount(row[key]), 0);
  return {
    label,
    ...last,
    income: String(sum("income")),
    expenses: String(sum("expenses")),
    surplus: String(sum("surplus")),
    contributions: String(sum("contributions")),
    debt_payments: String(sum("debt_payments")),
    debt_interest: String(sum("debt_interest")),
  };
}

function yearlyPoints(result: SimulationRun): Point[] {
  const baseline = new Map(result.baseline_months.map((row) => [row.month_index, row]));
  const points: Point[] = [];
  for (let start = 0; start < result.months.length; start += 12) {
    const rows = result.months.slice(start, start + 12);
    const baseRows = result.baseline_months.filter(
      (row) => row.month_index >= rows[0].month_index && row.month_index <= rows[rows.length - 1].month_index,
    );
    const scenario = aggregateYear(rows, `Year ${Math.ceil(rows[rows.length - 1].month_index / 12)}`);
    const baselineAggregate = aggregateYear(baseRows.length ? baseRows : rows, scenario.label);
    const baselineEnd = baseline.get(rows[rows.length - 1].month_index)
      ?? lastOf(result.baseline_months)
      ?? rows[rows.length - 1];
    points.push({
      label: scenario.label,
      scenario,
      baseline: {
        ...baselineAggregate,
        cash: baselineEnd.cash,
        emergency: baselineEnd.emergency,
        investments: baselineEnd.investments,
        net_worth: baselineEnd.net_worth,
        debt_balance: baselineEnd.debt_balance,
        forecast_sts: baselineEnd.forecast_sts,
        cash_flow: baselineEnd.cash_flow,
        obligations: baselineEnd.obligations,
        emergency_fund: baselineEnd.emergency_fund,
        investments_status: baselineEnd.investments_status,
        safe_to_spend: baselineEnd.safe_to_spend,
        net_worth_delta: baselineEnd.net_worth_delta,
      },
    });
  }
  return points;
}

export function SimulationResults({ result, currency }: { result: SimulationRun; currency: string }) {
  const palette = useChartPalette();
  const [period, setPeriod] = useState<Period>("yearly");
  const [comparison, setComparison] = useState<Comparison>("compare");
  const points = useMemo(
    () => period === "yearly" ? yearlyPoints(result) : result.months.map((row) => ({
      label: `M${row.month_index}`,
      scenario: row,
      baseline: result.baseline_months.find((item) => item.month_index === row.month_index) ?? row,
    })),
    [period, result],
  );
  const visible = useMemo(() => points.map((point) => ({
    label: point.label,
    rows: comparison === "compare"
      ? [{ key: "scenario" as const, label: "Scenario", row: point.scenario }, { key: "baseline" as const, label: "Baseline", row: point.baseline }]
      : [{ key: comparison, label: comparison === "scenario" ? "Scenario" : "Baseline", row: point[comparison] }],
  })), [points, comparison]);
  const labels = visible.map((point) => point.label);
  const seriesFor = (field: keyof SimulationMonth, name: string, key: string, color: string): import("echarts").LineSeriesOption => ({
    name,
    type: "line" as const,
    smooth: 0.28,
    showSymbol: period === "yearly",
    symbolSize: 7,
    lineStyle: { width: 3, color },
    itemStyle: { color },
    areaStyle: key === "scenario" ? { opacity: 0.08, color } : undefined,
    data: visible.map((point) => amount(point.rows.find((row) => row.key === key)!.row[field] as string)),
  });
  const baseOption = {
    backgroundColor: "transparent",
    animationDuration: 500,
    textStyle: { color: palette.ink, fontFamily: "inherit" },
    grid: { left: 12, right: 18, top: 28, bottom: 28, containLabel: true },
    tooltip: {
      trigger: "axis" as const,
      valueFormatter: (value: import("echarts").OptionDataValue | import("echarts").OptionDataValue[], _dataIndex: number) => {
        const scalar = Array.isArray(value) ? value[0] : value;
        const numeric = Number(scalar ?? 0);
        return money(Number.isFinite(numeric) ? numeric : 0, currency);
      },
    },
    legend: { top: 0, textStyle: { color: palette.muted }, itemWidth: 12, itemHeight: 8 },
    xAxis: {
      type: "category" as const,
      data: labels,
      boundaryGap: false,
      axisLine: { lineStyle: { color: palette.line } },
      axisLabel: { color: palette.muted, interval: period === "monthly" ? Math.max(0, Math.floor(labels.length / 10) - 1) : 0 },
    },
    yAxis: {
      type: "value" as const,
      axisLabel: { color: palette.muted, formatter: (value: string | number) => money(Number(value), currency) },
      splitLine: { lineStyle: { color: palette.line, opacity: 0.35 } },
    },
  };
  const netWorthOption = useMemo<EChartsOption>(() => ({
    ...baseOption,
    series: comparison === "compare"
      ? [seriesFor("net_worth", "Scenario", "scenario", palette.gold), seriesFor("net_worth", "Baseline", "baseline", palette.muted)]
      : [seriesFor("net_worth", comparison === "scenario" ? "Scenario" : "Baseline", comparison, palette.gold)],
  }), [visible, comparison, palette, currency, period]);
  const cashflowOption = useMemo<EChartsOption>(() => {
    const inflowSeries = visible[0].rows.map((entry) => ({
      name: `${entry.label} inflows`,
      type: "bar" as const,
      barMaxWidth: 18,
      itemStyle: {
        color: entry.key === "scenario" ? palette.accent : palette.muted,
        opacity: entry.key === "scenario" ? 0.9 : 0.45,
      },
      data: visible.map((item) => amount(item.rows.find((row) => row.key === entry.key)!.row.income)),
    }));
    const expenseSeries = visible[0].rows.map((entry) => ({
      name: `${entry.label} expenses`,
      type: "bar" as const,
      barMaxWidth: 18,
      itemStyle: {
        color: entry.key === "scenario" ? palette.gold : palette.warning,
        opacity: entry.key === "scenario" ? 0.9 : 0.45,
      },
      data: visible.map((item) => amount(item.rows.find((row) => row.key === entry.key)!.row.expenses)),
    }));
    return {
      ...baseOption,
      xAxis: { ...baseOption.xAxis, boundaryGap: true },
      series: [...inflowSeries, ...expenseSeries],
    };
  }, [visible, comparison, palette, currency, period]);
  const compositionOption = useMemo<EChartsOption>(() => {
    const entries = visible[0].rows;
    const compositionSeries: NonNullable<EChartsOption["series"]> = [];
    for (const entry of entries) {
      const suffix = entry.key === "scenario" ? " · Scenario" : " · Baseline";
      const opacity = entry.key === "scenario" ? 1 : 0.45;
      compositionSeries.push(
        { name: `Cash${suffix}`, type: "line", smooth: true, showSymbol: false, lineStyle: { width: 2, opacity, color: palette.accent }, data: visible.map((point) => amount(point.rows.find((row) => row.key === entry.key)!.row.cash)) },
        { name: `Emergency${suffix}`, type: "line", smooth: true, showSymbol: false, lineStyle: { width: 2, opacity, type: "dashed", color: palette.warning }, data: visible.map((point) => amount(point.rows.find((row) => row.key === entry.key)!.row.emergency)) },
        { name: `Investments${suffix}`, type: "line", smooth: true, showSymbol: false, lineStyle: { width: 2, opacity, color: palette.gold }, data: visible.map((point) => amount(point.rows.find((row) => row.key === entry.key)!.row.investments)) },
        { name: `Debt${suffix}`, type: "line", smooth: true, showSymbol: false, lineStyle: { width: 2, opacity, color: palette.critical }, data: visible.map((point) => amount(point.rows.find((row) => row.key === entry.key)!.row.debt_balance)) },
      );
    }
    return { ...baseOption, series: compositionSeries };
  }, [visible, comparison, palette, currency, period]);
  const surplusOption = useMemo<EChartsOption>(() => ({
    ...baseOption,
    xAxis: { ...baseOption.xAxis, boundaryGap: true },
    series: visible[0].rows.map((entry): import("echarts").BarSeriesOption => ({
      name: entry.label,
      type: "bar" as const,
      barMaxWidth: 28,
      itemStyle: { color: entry.key === "scenario" ? palette.gold : palette.muted, opacity: entry.key === "scenario" ? 0.95 : 0.5, borderRadius: [5, 5, 0, 0] },
      data: visible.map((point) => amount(point.rows.find((row) => row.key === entry.key)!.row.surplus)),
    })),
  }), [visible, comparison, palette, currency, period]);

  const last = result.summary;
  const finalNetWorth = amount(last.net_worth);
  const baselineNetWorth = amount(result.baseline_summary.net_worth);
  const finalYear = lastOf(yearlyPoints(result));
  const finalSurplus = finalYear ? amount(finalYear.scenario.surplus) : amount(last.surplus) * 12;
  const change = finalNetWorth - baselineNetWorth;
  const hasMovement = [result.months, result.baseline_months].some((path) =>
    path.some((row, index) => index > 0 && (
      row.net_worth !== path[0].net_worth || row.income !== path[0].income ||
      row.expenses !== path[0].expenses || row.cash !== path[0].cash
    )),
  );
  const checkpointRows = checkpoints(result);

  return (
    <section className="space-y-6" aria-labelledby="simulation-results-title">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-gold">Intelligence · Projection</p>
          <h2 id="simulation-results-title" className="mt-1 text-2xl font-semibold">Your household outlook</h2>
          <p className="mt-1 text-sm text-muted">{result.name} · {result.months.length / 12} year horizon · Illustrative nominal values</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="inline-flex rounded-lg border border-line p-1" aria-label="Chart time interval">
            <Button size="sm" type="button" variant={period === "monthly" ? "default" : "ghost"} onClick={() => setPeriod("monthly")} aria-pressed={period === "monthly"}>Monthly</Button>
            <Button size="sm" type="button" variant={period === "yearly" ? "default" : "ghost"} onClick={() => setPeriod("yearly")} aria-pressed={period === "yearly"}>Yearly</Button>
          </div>
          <div className="inline-flex rounded-lg border border-line p-1" aria-label="Projection comparison">
            <Button size="sm" type="button" variant={comparison === "compare" ? "default" : "ghost"} onClick={() => setComparison("compare")} aria-pressed={comparison === "compare"}>Compare</Button>
            <Button size="sm" type="button" variant={comparison === "scenario" ? "default" : "ghost"} onClick={() => setComparison("scenario")} aria-pressed={comparison === "scenario"}>Scenario</Button>
            <Button size="sm" type="button" variant={comparison === "baseline" ? "default" : "ghost"} onClick={() => setComparison("baseline")} aria-pressed={comparison === "baseline"}>Baseline</Button>
          </div>
        </div>
      </div>

      {!hasMovement ? (
        <div role="status" className="border border-warning/40 bg-warning/5 p-4 text-sm">
          <p className="font-semibold text-warning">This projection is flat across the selected period.</p>
          <p className="mt-1 text-muted">The simulation returned no meaningful month-to-month movement. Review the household income, budgets, allocation rules, obligations and investment assumptions before interpreting this as a forecast.</p>
        </div>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Projected net worth" value={last.net_worth} currency={currency} detail={<><MoneyChange amount={String(change)} currency={currency} /> <span className="text-muted">vs baseline</span></>} />
        <Metric label="Projected spendable cash" value={last.cash} currency={currency} detail={<>Baseline <MoneyAmount amount={result.baseline_summary.cash} currency={currency} /></>} />
        <Metric label="Investments" value={last.investments} currency={currency} detail={<>Baseline <MoneyAmount amount={result.baseline_summary.investments} currency={currency} /></>} />
        <Metric label="Annual surplus · final year" value={String(finalSurplus)} currency={currency} detail={<>Debt remaining <MoneyAmount amount={last.debt_balance} currency={currency} /></>} />
      </div>

      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
        <Status label="Cash flow" value={last.cash_flow} />
        <Status label="Obligations" value={last.obligations} />
        <Status label="Emergency fund" value={last.emergency_fund} />
        <Status label="Safe to Spend" value={last.safe_to_spend} />
      </div>

      {(["critical", "warning"].includes(last.cash_flow) || ["unfunded", "at risk"].includes(last.obligations) || ["critical", "warning"].includes(last.safe_to_spend) || last.emergency_fund === "warning") ? (
        <DecisionCard title="This scenario stresses the household" body="Review obligations and Safe to Spend before acting on a similar change in real life." href="/overview" severity="warning" />
      ) : null}

      <section className="space-y-3">
        <ChartHeading title="Wealth trajectory" description="Projected net worth over time, with the original household baseline for comparison." />
        <ChartShell option={netWorthOption} height={340} dataTable={{ caption: "Net worth projection", columns: ["Period", "Scenario", "Baseline"], rows: points.map((point) => [point.label, money(amount(point.scenario.net_worth), currency), money(amount(point.baseline.net_worth), currency)]) }} />
      </section>

      <div className="grid gap-5 xl:grid-cols-2">
        <section className="space-y-3">
          <ChartHeading title="Income & contributions vs expenses" description={period === "yearly" ? "Annual inflows, including expected contributions, compared with modeled costs." : "Monthly household inflows, including expected contributions, compared with modeled costs."} />
          <ChartShell option={cashflowOption} height={300} dataTable={{ caption: "Household inflows and modeled expenses", columns: ["Period", "Scenario inflows", "Scenario expenses"], rows: points.map((point) => [point.label, money(amount(point.scenario.income), currency), money(amount(point.scenario.expenses), currency)]) }} />
        </section>
        <section className="space-y-3">
          <ChartHeading title="Financial composition" description="Spendable cash, emergency reserves, investments and remaining debt." />
          <ChartShell option={compositionOption} height={300} dataTable={{ caption: "Financial composition", columns: ["Period", "Spendable cash", "Emergency", "Investments", "Debt"], rows: points.map((point) => [point.label, money(amount(point.scenario.cash), currency), money(amount(point.scenario.emergency), currency), money(amount(point.scenario.investments), currency), money(amount(point.scenario.debt_balance), currency)]) }} />
        </section>
        <section className="space-y-3 xl:col-span-2">
          <ChartHeading title="Household surplus" description={period === "yearly" ? "Total surplus generated during each year." : "Monthly surplus after modeled household costs."} />
          <ChartShell option={surplusOption} height={280} dataTable={{ caption: "Household surplus", columns: ["Period", "Scenario surplus", "Baseline surplus"], rows: points.map((point) => [point.label, money(amount(point.scenario.surplus), currency), money(amount(point.baseline.surplus), currency)]) }} />
        </section>
      </div>

      <section className="space-y-3">
        <div>
          <h3 className="text-lg font-semibold">Year-by-year breakdown</h3>
          <p className="text-sm text-muted">Exact year-end checkpoints from the monthly simulation. Expand the chart data tables for the full selected series.</p>
        </div>
        <div className="overflow-x-auto border border-line bg-surface">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
              <tr>{["Year", "Net worth", "Spendable cash", "Investments", "Debt", "Monthly income", "Monthly expenses", "Monthly surplus", "Cash flow"].map((heading) => <th key={heading} className="whitespace-nowrap px-3 py-3 font-medium">{heading}</th>)}</tr>
            </thead>
            <tbody>
              {checkpointRows.map((point) => (
                <tr key={point.label} className="border-b border-line last:border-0">
                  <td className="px-3 py-3 font-medium">{point.label}</td>
                  {[point.scenario.net_worth, point.scenario.cash, point.scenario.investments, point.scenario.debt_balance, point.scenario.income, point.scenario.expenses, point.scenario.surplus].map((value, index) => <td key={index} className="whitespace-nowrap px-3 py-3 tabular"><MoneyAmount amount={value} currency={currency} /></td>)}
                  <td className="px-3 py-3 capitalize">{point.scenario.cash_flow}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <p className="text-xs text-muted">Illustrative projection, not a guarantee or investment return forecast. Actual outcomes will differ as income, prices, obligations, taxes, fees and market returns change. Investment returns are assumptions, not promises. All scenario calculations use a copy of the household baseline; live balances are not modified.</p>
    </section>
  );
}

function Metric({ label, value, currency, detail }: { label: string; value: string; currency: string; detail: ReactNode }) {
  return (
    <div className="border border-line bg-surface p-4">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className="mt-2 text-xl font-semibold tabular"><MoneyAmount amount={value} currency={currency} /></p>
      <div className="mt-1 text-xs text-muted">{detail}</div>
    </div>
  );
}

function ChartHeading({ title, description }: { title: string; description: string }) {
  return <div><h3 className="text-base font-semibold">{title}</h3><p className="mt-1 text-sm text-muted">{description}</p></div>;
}

function Status({ label, value }: { label: string; value: string }) {
  const tone = ["critical", "unfunded", "paused"].includes(value)
    ? "text-critical"
    : ["warning", "at risk", "reduced"].includes(value)
      ? "text-warning"
      : "text-healthy";
  return (
    <div className="border border-line bg-surface px-4 py-3">
      <p className="text-xs uppercase tracking-wide text-muted">{label}</p>
      <p className={`mt-1 text-sm font-medium capitalize ${tone}`}>{value.replaceAll("_", " ")}</p>
    </div>
  );
}
