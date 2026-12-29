import { useEffect, useState } from "react";
import { financeApi } from "../services/api";
import { currency } from "../lib/format";
import type { Intelligence, ExpectedPayment } from "../types/finance";

export default function IntelligencePanel({ payments }: { payments: ExpectedPayment[] }) {
  const [data, setData] = useState<Intelligence | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    financeApi.intelligence().then(result => {
      if (active) setData(result);
    }).catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, [attempt]);
  return (
    <section className="panel">
      <h2>Predictive risk intelligence</h2>
      <p className="muted">Fictional training data · estimates for demonstration only</p>
      {error ? <button className="text-button" onClick={() => {
        setError(false); setData(null); setAttempt(n => n + 1);
      }}>Retry risk analysis</button> : !data ? <p>Calculating risk…</p> : <>
        <div className="cash-row"><span>Simulated shortfall probability</span>
          <strong>{(data.liquidity.shortfall_probability * 100).toFixed(1)}%</strong></div>
        <div className="cash-row"><span>90th percentile funding gap</span>
          <strong>{currency(data.liquidity.funding_gap_p90)}</strong></div>
        {data.payments.map(p => <div className="cash-row" key={p.payment_id}>
          <span>{payments.find(item => item.id === p.payment_id)?.source_name ?? `Payment ${p.payment_id}`}</span>
          <strong>{(p.late_probability * 100).toFixed(1)}% late risk · {p.estimated_days_if_late.toFixed(1)} days if late</strong>
        </div>)}
        <p className="muted">Holdout Brier score {data.evaluation.selected_brier.toFixed(3)} · baseline {data.evaluation.baseline_brier.toFixed(3)}. Lower is better. Selected {data.evaluation.selected_model}.</p>
        <p className="muted">{data.liquidity.assumption}</p>
      </>}
    </section>
  );
}
