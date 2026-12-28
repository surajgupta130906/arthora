import { useState } from "react";
import { Approve } from "./Operations";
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

type LockBill = { id?: unknown; due_date?: unknown; status?: unknown; priority?: unknown;
  settled_amount?: unknown; name?: unknown; planned_amount?: unknown };

export function BillLocks({ bills, locks, disabled, onChange }: {
  bills: LockBill[]; locks: number[]; disabled: boolean; onChange: (ids: number[]) => void;
}) {
  const [today] = useState(() => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Kolkata" }));
  const available = bills.filter(b => b.status === "planned" && !Number(b.settled_amount) &&
    ["optional", "normal"].includes(String(b.priority)) && String(b.due_date) >= today);
  return <details className="plan-details">
    <summary>Keep individual bill dates fixed · {locks.length} selected</summary>
    <p className="ws-help">Critical, high-priority, overdue and partly paid bills are always fixed. Select any other dates to protect in this scenario.</p>
    {!available.length && <p className="ws-help">No other bills to choose from.</p>}
    {available.map(b => {
      const id = Number(b.id);
      return <label className="op-check" key={id}>
        <input type="checkbox" disabled={disabled} checked={locks.includes(id)}
          onChange={e => onChange(e.target.checked ? [...locks,id] : locks.filter(n => n !== id))}/>
        {String(b.name)} · {formatDate(String(b.due_date))} · {currency(Number(b.planned_amount))}
      </label>;
    })}
  </details>;
}

export function PaymentPlan({ result, access }: { result: MultipleDelayScenario;
  access?: { token: string; orgId: number; saved: () => void } }) {
  const { planning, scenario } = result;
  const bills = scenario.timeline.filter(row => row.type === "outflow");
  const shortfalls = new Map(scenario.affected_obligations.map(item => [item.event_id, item.unfunded_amount]));
  if (!planning) return null;
  const best = planning.combined;
  const approve = (choice: string) => access && <Approve key={planning.snapshot+choice} plan={planning} choice={choice} {...access}/>;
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
      {best && <div className="op-best">
        <h3>Lowest peak shortage · {currency(best.remaining_gap)}</h3>
        <p className="ws-help">These steps work together. The comparison assumes no fees, receipts before bills and agreement on the new dates.</p>
        {best.actions.map(a => <div className="plan-head plan-bill" key={a.event_id}>
          <div><strong>{a.kind === "collect" ? "Collect from " : "Reschedule "}{a.name}</strong>
            <small>{formatDate(a.from_date)} → {formatDate(a.to_date)}</small></div>
          <strong>{currency(a.amount)}</strong>
        </div>)}
        <p>{currency(best.gap_reduction)} less peak funding needed · Closing cash {currency(best.closing_balance)}</p>
        {best.first_shortage_date && <p>First remaining shortage on {formatDate(best.first_shortage_date)}</p>}
        {best.affected.map(b => <p className="ws-help" key={b.event_id}>{b.name} · {currency(b.unfunded_amount)} short</p>)}
        <details className="plan-details"><summary>How this plan was chosen</summary>
          <p className="ws-help">We compare earlier collections from the originally expected date and bill extensions to scheduled receipt dates within your limit. The goal is the smallest peak cash gap. We remove changes that are unnecessary for that result. Real collection dates and fees may differ.</p>
        </details>
        {approve("combined")}
      </div>}
      <h3>Single changes</h3>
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
        {approve(option.kind)}
      </article>)}</div>
      {planning.truncated && <p className="ws-help">Only the 12 largest eligible items per option were tested.</p>}
      <p className="ws-help">These are previews. No payment or date has changed. Confirm terms and any fees with the other party before you approve changes in your records. Fees are excluded.</p>
    </>}
  </section>;
}
