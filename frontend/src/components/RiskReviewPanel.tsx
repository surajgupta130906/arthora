import { useEffect, useState } from "react";
import { currency, formatDate } from "../lib/format";
import { workspaceClient } from "../services/workspaceApi";
import type { MultipleDelayScenario } from "../types/finance";
import type { RiskReview } from "./useSectionNavigation";
import CashFlowChart from "./charts/CashFlowChart";
import { PaymentPlan } from "./PaymentPlan";

// Separate from the editable simulator so a review never replaces a manual scenario.
export default function RiskReviewPanel({ token = "", orgId, review, dark, revision, manual }: {
  token?: string; orgId?: number; review: RiskReview; dark: boolean; revision: number; manual: () => void;
}) {
  const [result, setResult] = useState<MultipleDelayScenario>();
  const [error, setError] = useState("");
  const stale = "Payment details changed. Go back and run the analysis again.";
  useEffect(() => {
    if (review.revision !== revision) return;
    const controller = new AbortController();
    const path = orgId ? "/workspaces/" + orgId : "/demo";
    workspaceClient(token).post<MultipleDelayScenario>(path + "/simulate-delays", {
      delays: review.payments.map(p => ({ payment_id: p.id, delay_days: p.days })), max_extension_days: 7,
    }, { signal: controller.signal }).then(({ data }) => {
      if (controller.signal.aborted) return;
      const matches = new Map(data.delayed_payments.map(p => [p.payment_id, p]));
      if (matches.size !== review.payments.length || review.payments.some(p => {
        const m = matches.get(p.id);
        return !m || m.original_date !== p.scheduled || m.delay_days !== p.days ||
          Number(m.amount) !== Number(p.amount) || m.name !== p.name;
      })) setError(stale);
      else setResult(data);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Couldn’t compare this payment. Go back to check the latest estimate.");
    });
    return () => controller.abort();
  }, [orgId, review, token, revision]);
  const failure = revision !== review.revision ? stale : error;
  const [first] = review.payments;
  return <>
    <section className="panel ws-card">
      <div className="ins-tools"><div><div className="eyebrow">PAYMENT RISK · DECISION LAB</div>
        <h2>{review.payments.length > 1 ? review.payments.length + " delayed receipts" : first.name + " · " + currency(first.amount)}</h2></div>
        <button className="ws-secondary" onClick={manual}>Open manual simulator</button></div>
      {failure ? <p role="alert">{failure}</p> : result ? <>
        {result.delayed_payments.map(p => <div className="ins-row" key={p.payment_id}>
          <strong>{p.name} · #{p.payment_id} · {currency(p.amount)}</strong>
          <span>{formatDate(p.original_date)} → {formatDate(p.revised_date)} (+{p.delay_days} days)</span>
        </div>)}
        <div className="ws-metrics">
          <article className="ws-metric"><small>Scheduled gap</small><strong>{currency(result.baseline.maximum_funding_gap)}</strong></article>
          <article className="ws-metric"><small>Gap if late</small><strong>{currency(result.scenario.maximum_funding_gap)}</strong></article>
          <article className="ws-metric"><small>Extra cash needed</small><strong>{currency(result.additional_funding_gap)}</strong></article>
        </div>
        <CashFlowChart forecast={result.scenario} baseline={result.baseline} dark={dark}/>
        <p className="ws-help">This separate preview compares early collections and eligible bill extensions of up to seven days. Your manual scenario and ledger stay unchanged.</p>
      </> : <p role="status">Comparing the estimated delay with the schedule…</p>}
    </section>
    {!failure && result && <PaymentPlan result={result}/>}
  </>;
}
