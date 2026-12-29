import { ArrowRight, CalendarDays, ChevronRight, CircleCheck, Clock, HandCoins } from "lucide-react";
import { currency, formatDate } from "../lib/format";
import type { Intelligence, PaymentImpact } from "../types/finance";
import type { Receipt } from "./Insights";
import type { RiskReview } from "./useSectionNavigation";
import "./PaymentActions.css";

type Props = {
  pending: Receipt[]; risk: Pick<Intelligence, "payments" | "quality" | "impacts">;
  selected?: number; select: (id: number) => void; open: (name: string) => void;
  review: (scenario: RiskReview) => void; revision: number;
};
const percent = (n: number) => (100 * n).toFixed(1) + "%";

function Request({ impact, payment }: { impact: PaymentImpact; payment: Receipt }) {
  const { requests, request_total, remainder, arrival, scheduled } = impact;
  const overdue = payment.days_until_due < 0;
  if (!requests.length) return <div className="pay-advice safe">
    <strong><CircleCheck size={17}/>{overdue ? "Follow up on the overdue invoice" : "Confirm the collection date"}</strong>
    <p>Ask {payment.name} to confirm {currency(payment.outstanding)} by {formatDate(overdue ? arrival : scheduled)}.
      {" "}{impact.delay_days ? "This delay adds no new funding need." : "The scheduled date already allows for this delay."}</p>
  </div>;
  return <div className="pay-advice">
    <strong><HandCoins size={18}/>{remainder > 0 ? "Request a partial payment" : "Request the outstanding amount"}</strong>
    <p>Ask {payment.name} for <b>{currency(requests[0].amount)} by {formatDate(requests[0].date)}</b>.
      {requests.slice(1).map(part => <span key={part.date}> Then request <b>{currency(part.amount)} by {formatDate(part.date)}</b>.</span>)}
      {remainder > 0 && <> The remaining {currency(remainder)} can arrive on {formatDate(arrival)}.</>}</p>
    <small>{requests.length > 1 && <>Total requested early · {currency(request_total)}. </>}
      {impact.baseline_gap > 0 ? <>This protects the original bill coverage. The existing gap of {currency(impact.baseline_gap)} still needs funding.</>
        : "This is the smallest early payment plan that keeps every scheduled bill covered."}</small>
  </div>;
}

export default function PaymentActions({ pending, risk, selected, select, open, review, revision }: Props) {
  const scores = new Map(risk.payments.map(s => [s.payment_id, s]));
  const list = pending.map(p => ({ p, score: scores.get(p.id), impact: risk.impacts?.[p.id] }))
    .sort((a,b) => (b.impact?.extra_gap ?? 0) - (a.impact?.extra_gap ?? 0)
      || (b.impact?.request_total ?? 0) - (a.impact?.request_total ?? 0)
      || (b.score?.late_probability ?? -1) - (a.score?.late_probability ?? -1) || a.p.id - b.p.id);
  const active = list.find(row => row.p.id === selected) ?? list[0];
  if (!active) return <section id="risk-invoices" tabIndex={-1} className="panel">No pending payments to assess.</section>;
  const { p, score, impact } = active;
  const quality = risk.quality;
  return <section id="risk-invoices" tabIndex={-1} className="panel ws-card pay-actions">
    <div className="ins-tools"><h2>Which customers should I contact first?</h2>
      {quality && <small>Scored {quality.scored} of {quality.pending} · {quality.history_count} dated receipts</small>}
    </div>
    <p className="ws-help">Largest extra cash gap first. Each estimate delays one receipt across the full schedule and keeps all other dates fixed.</p>
    <div className="pay-grid">
      <div className="pay-list" role="group" aria-label="Select a customer payment">
        {list.map(({ p: item, score: estimate, impact: effect }) =>
          <button key={item.id} aria-pressed={item.id === p.id} onClick={() => select(item.id)}>
            <span><b>{item.name}</b><small>{currency(item.outstanding)} · #{item.id}</small></span>
            <span><b className={effect?.extra_gap ? "negative" : ""}>{effect?.extra_gap ? currency(effect.extra_gap) + " extra" : effect ? "No extra gap" : "Unscored"}</b>
              <small>{item.days_until_due < 0 ? "Overdue" : estimate ? percent(estimate.late_probability) + " late risk" : "Check dates"}</small></span>
            <ChevronRight size={16}/>
          </button>)}
      </div>
      <div className="pay-focus" aria-live="polite">
        <div className="ins-tools"><h3>{p.name}</h3><strong>{currency(p.outstanding)}</strong></div>
        <small>Invoice #{p.id} · Due {formatDate(p.due)}</small>
        {score && impact ? <>
          <div className="pay-date"><Clock size={16}/>
            <span>{p.days_until_due < 0 ? "Already overdue" : percent(score.late_probability) + " chance of delay · " + score.estimated_days_if_late.toFixed(1) + " days if late"}</span>
          </div>
          {p.days_until_due >= 0 && <span aria-hidden="true" className="risk-scale"><i style={{width: percent(score.late_probability)}}/></span>}
          <div className="pay-when"><CalendarDays size={16}/><span>Planned {formatDate(impact.scheduled)}</span> <ArrowRight size={15}/><span>If late {formatDate(impact.arrival)}</span></div>
          <small>{score.history_count ? percent(score.prior_late_rate) + " late across " + score.history_count + " receipts before issue" : "No prior receipts for this customer. Estimate uses the wider business history."}</small>
          <div className="pay-stats">
            <div><small>Peak gap if late</small><b className={impact.peak_gap ? "negative" : "positive"}>{currency(impact.peak_gap)}</b></div>
            <div><small>Lowest cash balance</small><b className={impact.lowest_balance < 0 ? "negative" : ""}>{currency(impact.lowest_balance)}</b></div>
          </div>
          {impact.baseline_gap > 0 && <small>Existing gap {currency(impact.baseline_gap)} · additional gap {currency(impact.extra_gap)}</small>}
          {impact.affected.length ? <div className="pay-bills">
            {impact.affected.map(b => <div key={b.id}><span><b>{b.name}</b><small>{formatDate(b.date)} · {b.priority} priority</small></span>
              <strong className="negative">{currency(b.extra_short)} additional gap</strong></div>)}
          </div> : <small>No additional bills lose funding in this scenario.</small>}
          <Request impact={impact} payment={p}/>
        </> : <p className="ws-help">{p.can_estimate ? "Check the payment details and refresh the analysis." : "Add a valid invoice issue date to estimate the impact."}</p>}
        <div className="ws-actions">
          {impact && impact.delay_days > 0 && <button className="ws-primary" onClick={() => review({revision, payments:[{id:p.id,
            name:p.name, days:impact.delay_days, scheduled:impact.scheduled, amount:p.outstanding}]})}>
            Review in Decision Lab <ArrowRight size={16}/></button>}
          <button className="ws-secondary" onClick={() => open(p.name)}>View invoices</button>
        </div>
      </div>
    </div>
    {quality && Object.values(quality.excluded).some(n => n > 0) && <small>Excluded records · {quality.excluded.missing_dates} missing dates · {quality.excluded.future} future · {quality.excluded.invalid} invalid</small>}
    <small>These are estimates. No messages are sent and no payment dates are changed.</small>
  </section>;
}
