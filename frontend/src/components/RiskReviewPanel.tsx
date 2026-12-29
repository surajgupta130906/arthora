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
      delays: [{ payment_id: review.id, delay_days: review.days }], max_extension_days: 7,
    }, { signal: controller.signal }).then(({ data }) => {
      if (controller.signal.aborted) return;
      const match = data.delayed_payments[0];
      if (!match || match.payment_id !== review.id || match.original_date !== review.scheduled ||
          Number(match.amount) !== Number(review.amount) || match.name !== review.name) setError(stale);
      else setResult(data);
    }).catch(() => {
      if (!controller.signal.aborted) setError("Couldn’t compare this payment. Go back to check the latest estimate.");
    });
    return () => controller.abort();
  }, [orgId, review, token, revision]);
  const failure = revision !== review.revision ? stale : error;
  const payment = result?.delayed_payments[0];
  return <>
    <section className="panel ws-card">
      <div className="ins-tools"><div><div className="eyebrow">PAYMENT RISK · DECISION LAB</div>
        <h2>{review.name} · {currency(review.amount)}</h2></div>
        <button className="ws-secondary" onClick={manual}>Open manual simulator</button></div>
      {failure ? <p role="alert">{failure}</p> : result && payment ? <>
        <p>What if this receipt arrives on <strong>{formatDate(payment.revised_date)}</strong>,
          {" "}{review.days} {review.days === 1 ? "day" : "days"} after the scheduled date of {formatDate(review.scheduled)}?</p>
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
