import { formatDate } from "../lib/format";
import type { Intelligence } from "../types/finance";

type Risk = Pick<Intelligence, "evaluation" | "monitoring" | "registry"> & { limitations?: string };
const pct = (n: number) => (n * 100).toFixed(1) + "%";
const days = (n: number | null) => n == null ? "No late examples" : n.toFixed(2) + " days";

export default function PredictionQuality({ risk }: { risk: Risk }) {
  const { evaluation: e, registry, monitoring: m } = risk;
  const baseline = e.selected_model === "customer-baseline-v1";
  const pooled = e.selected_model === "pooled-customer-v1";
  const method = pooled ? "customer history adjusted towards the business average"
    : (e.calibrated ? "a calibrated logistic model" : "a logistic model");
  const duration = e.days_method === "ridge" ? "ridge regression" : e.days_method === "customer"
    ? "the customer’s usual delay adjusted towards the business average" : "the business’s average delay";
  const evidence = e.selection?.comparisons[e.selected_model];
  const worse = e.selected_brier > e.baseline_brier;
  return <section id="risk-quality" tabIndex={-1} className="panel ws-card">
    <div className="ins-tools">
      <h2>Prediction quality</h2>
      {registry && <span className="ws-help">{registry.version} · {registry.id ?
        "Model #" + registry.id + " · " + formatDate(registry.trained_on!) : "Unsaved preview"}</span>}
    </div>
    <p>{baseline ? "Using customer payment history, with the business average for new customers."
      : <>The estimate uses {method}{e.model_weight != null && <> for {pct(e.model_weight)} of the forecast and customer history for the rest</>}.</>}</p>
    <p className="ws-help">{e.limited_validation ? "Too little varied history for a reliable comparison."
      : baseline ? "Other methods did not improve enough across the earlier periods to replace the simpler estimate."
      : evidence && e.selection ? "The chosen method beat customer history in " + evidence.wins + " of " + e.selection.windows + " earlier periods." : ""}
      {" "}Delay length uses {duration}.</p>
    <div className="ins-charts">
      <div className="ins-detail">
        <strong>{e.selected_brier < e.baseline_brier ? "Lower probability error" : worse ? "Higher probability error" : "Same probability error"}</strong>
        <p className="ws-help">{e.test_count} settled invoices in the final test</p>
        <div><span>Selected estimate</span><b>{e.selected_brier.toFixed(4)}</b></div>
        <div><span>Customer history</span><b>{e.baseline_brier.toFixed(4)}</b></div>
      </div>
      <div className="ins-detail">
        <strong>Average delay error</strong>
        <p className="ws-help">{e.late_count} late receipts in the final test</p>
        <div><span>Selected estimate</span><b>{days(e.late_days_mae)}</b></div>
        <div><span>Business average</span><b>{days(e.baseline_mae)}</b></div>
      </div>
    </div>
    <p className="ws-help">Lower scores are better. Probability error uses the Brier score. A score of zero means every probability matched its outcome exactly.</p>
    {worse && <p className="ws-alert">Customer history performed better on the final test. Check the payment dates with your customers before relying on this forecast.</p>}
    {e.late_days_mae != null && e.baseline_mae != null && e.late_days_mae > e.baseline_mae &&
      <p className="ws-alert">The business average was closer to actual delays on this test. Compare a longer delay in Decision Lab.</p>}
    {m && <>
      <div className="ins-row"><span>Tracked predictions across versions</span>
        <strong>{m.evaluated} checked · {m.waiting} awaiting payment</strong></div>
      {m.review && <p className="ws-alert">Tracked results favour the simple estimate. Review the timing before making commitments.</p>}
      {m.brier == null ? <p className="ws-help">Tracking compares the first saved estimate with payments received on a later day.</p> :
        <p className="ws-help">Tracked probability error {m.brier.toFixed(4)} · customer history {m.baseline_brier?.toFixed(4)}.
          {m.late_days_mae != null && " Delay error averaged " + days(m.late_days_mae) + "."}</p>}
      {!!m.overdue && <p className="ws-help">{m.overdue} awaiting payment are already late. Including them, probability error is {m.including_overdue_brier?.toFixed(4)}
        {" "}against {m.including_overdue_baseline?.toFixed(4)} for customer history. Their final delays are still unknown.</p>}
      {m.excluded > 0 && <p className="ws-help">{m.excluded} tracked records excluded after changes, removal or same-day settlement.</p>}
    </>}
    {e.reliability && <details><summary>How often did customers actually pay late?</summary>
      <p className="ws-help">Invoices grouped by estimated risk in the final test. Small groups can vary widely.</p>
      {e.reliability.map(group => <div className="ins-row" key={group.from}>
        <span>{pct(group.predicted)} predicted · {group.count} {group.count === 1 ? "invoice" : "invoices"}</span>
        <strong>{pct(group.observed)} actually late</strong>
      </div>)}
    </details>}
    <details><summary>How were the estimates tested?</summary>
      <p className="ws-help">We compared methods on {e.validation_count} earlier receipts.
        Each period used only outcomes known before it began. Earlier receipts can later be used for training.</p>
      {e.windows?.map(w => <div className="ins-row" key={w.start}>
        <span>From {formatDate(w.start)} · {w.known} known · {w.count} tested</span>
        <strong>{w.selected_brier.toFixed(4)} selected · {w.baseline_brier.toFixed(4)} baseline</strong>
      </div>)}
      <p className="ws-help">The final fit used {e.train_count} training and {e.calibration_count} calibration receipts.
        {" "}{e.excluded_count} were left out at date boundaries. Invoices issued from {formatDate(e.cutoff)} were reserved for the final test.</p>
      <div className="ins-row"><span>Logistic model / customer baseline</span><strong>{e.brier.toFixed(4)} / {e.baseline_brier.toFixed(4)}</strong></div>
      {risk.limitations && <p className="ws-help">{risk.limitations}</p>}
    </details>
  </section>;
}
