import { PillGroup } from "./MotionControls";
import { ArrowRight, CalendarDays, HandCoins, Layers } from "lucide-react";
import type { CollectionPlan, Intelligence, JointCase, JointRisk } from "../types/finance";
import { currency, formatDate } from "../lib/format";
import type { RiskReview } from "./useSectionNavigation";
import "./JointRiskPanel.css";

const scenarios = {
  pair: ["Key pair", "These two receipts leave the largest gap at a bill when both slip 15 days past schedule."],
  estimated: ["Estimated delays", "Each scored invoice arrives at its estimated date if late. Unscored invoices keep their dates."],
  all15: ["All +15 days", "Every pending receipt moves 15 days past its scheduled date."],
  severe: ["All +90 days", "Every pending receipt moves 90 days past its scheduled date. All are eventually paid."],
} as const;
const pct = (value: number) => (100 * value).toFixed(1) + "%";

function Requests({ plan }: { plan: CollectionPlan }) {
  return <div className="joint-steps">
    {plan.actions.map(a => <div key={a.id + "/" + a.date}>
      <span>By {formatDate(a.date)}<strong>{a.name} · #{a.id}</strong></span>
      <b>{currency(a.amount)}</b>
    </div>)}
  </div>;
}

type Props = {
  joint: JointRisk; simulation?: Intelligence["liquidity"]; revision: number;
  choice?: JointCase; choose: (key: JointCase) => void; review: (input: RiskReview) => void;
};

export default function JointRiskPanel({ joint, simulation, revision, choice, choose, review }: Props) {
  const { cases, linked, baseline_gap } = joint;
  const keys = (Object.keys(scenarios) as JointCase[]).filter(key => cases[key]);
  const active = choice && cases[choice] ? choice : keys[0];
  const scenario = cases[active];
  if (!scenario) return null;
  const { moves, affected, plans, first_need } = scenario;
  const [plan, alternative] = plans;
  const contacts = (p: CollectionPlan) => new Set(p.actions.map(a => a.name)).size;
  const fewerContacts = alternative && Number(plan.total) === Number(alternative.total)
    && contacts(plan) < contacts(alternative);
  const worst = keys.reduce((a, b) => Number(cases[a]!.peak_gap) > Number(cases[b]!.peak_gap) ? a : b);
  const eligible = moves.length <= 100 && moves.every(m => m.delay_days <= 90);
  const compare = () => review({revision, payments: moves.map(m => ({
    id: m.payment_id, name: m.name, days: m.delay_days, scheduled: m.original_date, amount: Number(m.amount),
  }))});
  return <section id="risk-combined" tabIndex={-1} className="panel ws-card joint">
    <div className="ins-tools"><h2>What if several payments arrive late?</h2>
      <small><Layers size={15}/> Full schedule · {joint.count} pending</small></div>
    <div className="joint-range">
      <div><span>Best case · on schedule</span><b>{currency(baseline_gap)}</b></div>
      {simulation && Number.isFinite(simulation.mean_gap) &&
        <div><span>Expected · average peak gap</span><b>{currency(simulation.mean_gap)}</b></div>}
      {cases.severe && <div><span>Worst tested · {scenarios[worst][0]}</span><b>{currency(cases[worst]!.peak_gap)}</b></div>}
    </div>
    {simulation && linked ? <details className="joint-link">
      <summary>{pct(simulation.overlap_probability)} of simulations had overlapping delays</summary>
      <p>Two or more receipts were missing at the same time. The average above uses {simulation.simulations} simulations with independent delays. Unscored invoices stay on schedule.</p>
      <div className="joint-table">
        <span>Assumption</span><span>Overlap</span><span>Cash short</span><span>Mean peak gap</span>
        <b>Independent</b><b>{pct(simulation.overlap_probability)}</b><b>{pct(simulation.shortfall_probability)}</b><b>{currency(simulation.mean_gap)}</b>
        <b>Shared shock</b><b>{pct(linked.overlap_probability)}</b><b>{pct(linked.shortfall_probability)}</b><b>{currency(linked.mean_gap)}</b>
      </div>
      <p>The shared shock uses one random draw for all customers, so delays can occur together more often. Each invoice keeps its own chance of being late. This is a stress test. Actual customer correlations are unknown.</p>
    </details> : <p className="ws-help">These stress tests use scheduled dates. Overlap probabilities need at least two scored invoices.</p>}
    <PillGroup className="ins-options" label="Combined delay scenario">
      {keys.map(key => <button key={key} aria-pressed={key === active} onClick={() => choose(key)}>{scenarios[key][0]}</button>)}
    </PillGroup>
    <div aria-live="polite" className="joint-body">
      <p className="ws-help">{scenarios[active][1]}</p>
      <details key={active} className="joint-invoices">
        <summary>{moves.length <= 2 ? moves.map(m => m.name).join(" + ") : moves.length + " delayed receipts"} · See dates</summary>
        {moves.map(m => <div key={m.payment_id} className="ins-row"><span>{m.name} · #{m.payment_id} · {currency(m.amount)}</span>
          <span>{formatDate(m.original_date)} → {formatDate(m.revised_date)}</span></div>)}
      </details>
      <div className="joint-grid">
        <div className="joint-impact">
          <h3><CalendarDays size={17}/> Bill impact</h3>
          <strong className={Number(scenario.extra_gap) ? "negative" : ""}>{currency(scenario.peak_gap)} peak gap</strong>
          <p>{currency(scenario.extra_gap)} above schedule{first_need && " · First action by " + formatDate(first_need)}</p>
          {affected.length ? <div className="joint-steps">{affected.map(b => <div key={b.id}>
            <span>{formatDate(b.date)} · {b.priority}<strong>{b.name}</strong></span>
            <span>Extra short<b className="negative">{currency(b.extra_short)}</b></span>
          </div>)}</div> : <p>No additional bill coverage is lost.</p>}
        </div>
        <div className="joint-plan">
          <h3><HandCoins size={18}/> Recommended action</h3>
          {plan ? <>
            <strong>Collect {currency(plan.total)} early</strong>
            <p>The smallest total that protects scheduled bill coverage without moving any bill dates.</p>
            {fewerContacts && <p>This plan reaches the same target with fewer customers to contact.</p>}
            <Requests plan={plan}/>
            <p><b>Peak gap after collection · {currency(plan.remaining_gap)}</b></p>
            {alternative && <details key={active}><summary>Alternative · {currency(alternative.total)} early</summary>
              <Requests plan={alternative}/>
              <p>Remaining gap {currency(alternative.remaining_gap)}. {Number(alternative.total) > Number(plan.total)
                ? "This asks for more money early." : "Both plans need the same total. Compare who can commit by each date."}</p>
            </details>}
          </> : <><strong>Confirm the new dates</strong><p>These delays need no additional early collections.</p></>}
          {Number(baseline_gap) > 0 && <p>The existing {currency(baseline_gap)} shortfall still needs funding.</p>}
        </div>
      </div>
    </div>
    <div className="ins-tools">
      {eligible ? <button className="ws-primary" onClick={compare}>Compare in Decision Lab <ArrowRight size={16}/></button>
        : <span className="ws-help">Decision Lab accepts up to 100 receipts and 90 days per delay. This report includes the full scenario.</span>}
      <small>Preview only. No messages sent or dates changed.</small>
    </div>
  </section>;
}
