import { currency, formatDate } from "../lib/format";
import type { MultipleDelayScenario } from "../types/finance";
import "./Planning.css";

export function ExtensionLimit({ value, onChange, disabled }: { value: number; disabled?: boolean; onChange: (days: number) => void }) {
  return <label className="extension-limit">Maximum bill extension
    <select disabled={disabled} value={value} onChange={e => onChange(Number(e.target.value))}>
      {[0, 7, 15, 30].map(days => <option key={days} value={days}>{days ? days + " days" : "Keep all dates fixed"}</option>)}
    </select>
  </label>;
}

export function PaymentPlan({ result }: { result: MultipleDelayScenario }) {
  const { planning, scenario } = result;
  const bills = scenario.timeline.filter(row => row.type === "outflow");
  const shortfalls = new Map(scenario.affected_obligations.map(item => [item.event_id, item.unfunded_amount]));
  if (!planning) return null;
  return <section className="panel ws-card payment-plan">
    <h2>Payment priorities</h2>
    <p className="ws-help">Bills are ordered by due date. For the same day, receipts arrive first, then critical, high, normal and optional bills. Overdue bills appear today.</p>
    {!bills.length ? <p>No outstanding bills.</p> : <details className="plan-details" open>
      <summary>Payment order · {bills.length} bills</summary>
      {bills.map((bill, index) => <div className="plan-head plan-bill" key={bill.event_id}>
        <div><strong>{index + 1}. {bill.name}</strong><small>{formatDate(bill.date)} · {bill.priority} priority</small></div>
        <div><strong>{currency(bill.amount)}</strong>{shortfalls.has(bill.event_id)
          ? <small className="negative">{currency(shortfalls.get(bill.event_id)!)} short</small> : <small>Covered</small>}</div>
      </div>)}
    </details>}
    <h2>Ways to reduce the shortage</h2>
    {!result.has_shortage ? <p className="positive">All scheduled payments are covered. No timing changes needed.</p> : <>
      <p>Peak shortage with these delays <strong>{currency(scenario.maximum_funding_gap)}</strong></p>
      <p className="ws-help">Each option is a separate estimate. Critical, high-priority, overdue and partly paid bills keep their dates.
        {planning.extension_days ? ` Other bills may move to the next receipt within ${planning.extension_days} days of their due date.` : " All bill dates are fixed."}</p>
      {planning.options.length === 0 && <p role="status">No single timing change tested reduces or postpones the shortage. Review the uncovered bills and confirm incoming payments.</p>}
      <div className="plan-options">{planning.options.map(option => <article key={option.kind}>
        <h3>{option.kind === "collect" ? "Request an earlier receipt" : option.kind === "optional" ? "Postpone optional spending" : "Negotiate a new due date"}</h3>
        {option.kind === "collect" ? <div>
          <p>Ask <strong>{option.name}</strong> for {currency(option.amount)} of the receipt expected on {formatDate(option.from_date)}.</p>
          {option.instalments.map(part => <small key={part.date}>{currency(part.amount)} by {formatDate(part.date)}</small>)}
        </div> : <p>Move <strong>{option.name}</strong> · {currency(option.amount)} from {formatDate(option.from_date)} to {formatDate(option.to_date)}.</p>}
        <div><small>Remaining peak shortage</small><strong className={Number(option.remaining_gap) ? "negative" : "positive"}>{currency(option.remaining_gap)}</strong></div>
        <p>{Number(option.gap_reduction) ? currency(option.gap_reduction) + " less funding needed." : "The shortage starts later, but the peak is unchanged."}</p>
        {option.first_shortage_date && <p>First shortage on {formatDate(option.first_shortage_date)}.</p>}
        {option.affected.map(item => <small key={item.event_id}>{item.name} · {currency(item.unfunded_amount)} short</small>)}
      </article>)}</div>
      {planning.truncated && <p className="ws-help">Only the 12 largest eligible items per option were tested.</p>}
      <p className="ws-help">These are previews. No payment or date has changed. Confirm terms and any fees with the other party before you approve changes in your records. Fees are excluded.</p>
    </>}
  </section>;
}
