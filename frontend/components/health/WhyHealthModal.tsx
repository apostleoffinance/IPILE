import { useEffect, useState } from "react";
import { Modal } from "@/components/shared/Modal";
import { explainFinancialHealth, type HealthScore } from "@/lib/api";

export function WhyHealthModal({
  fallback,
  onClose,
}: {
  fallback: HealthScore;
  onClose: () => void;
}) {
  const [health, setHealth] = useState<HealthScore>(fallback);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    explainFinancialHealth().then(setHealth).catch((err: Error) => setError(err.message));
  }, []);

  return (
    <Modal title={`Why ${health.score}?`} onClose={onClose}>
      <div className="max-h-[70vh] space-y-4 overflow-y-auto text-sm">
        <p className="text-muted">
          {health.assessment?.score_status === "provisional" ? "Provisional assessment. " : ""}
          {health.label}. Your score reflects assessed, applicable areas only.
        </p>
        {health.assessment ? (
          <div className="rounded-md border border-line p-3 text-xs">
            <p><strong>{health.assessment.assessment_coverage_pct}% assessment coverage</strong></p>
            <p className="mt-1 text-muted">
              Applicable weight: {health.assessment.applicable_weight} · Not applicable: {health.assessment.not_applicable_weight} · Insufficient data: {health.assessment.insufficient_weight}
            </p>
            <p className="mt-1 text-muted">
              Not-applicable criteria are excluded from the score. Insufficient-data criteria earn no points and make the assessment provisional.
            </p>
          </div>
        ) : null}
        {error ? <p className="text-critical">{error}</p> : null}
        {health.components.map((row) => (
          <div key={row.key} className="rounded-md border border-line p-3">
            <div className="flex items-baseline justify-between">
              <p className="capitalize">{row.key.replaceAll("_", " ")}</p>
              <p className="tabular">
                {row.status === "not_applicable" ? "Not applicable" : row.status === "insufficient_data" ? "Needs data" : `${row.points} / ${row.weight}`}
              </p>
            </div>
            {row.reason ? <p className="mt-2 text-xs text-muted">{row.reason}</p> : null}
            <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-muted">
              {Object.entries(row.inputs).map(([key, value]) => (
                <div key={key} className="contents">
                  <dt className="capitalize">{key.replaceAll("_", " ")}</dt>
                  <dd className="tabular text-right text-ink">{String(value)}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </div>
    </Modal>
  );
}
