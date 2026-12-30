import { PillGroup, Skeleton, ProgressButton } from "./MotionControls";
import { useState, type ReactNode } from "react";
import { ArrowRight, ChartColumn, Users, ShieldQuestion, Wallet } from "lucide-react";
import { useReport } from "../lib/useReport";
import { currency, formatDate } from "../lib/format";
import { customerQuery, expenseQuery, initialQuery, type Query } from "../lib/recordQuery";
import DelayPlanner from "./DelayPlanner";
import { useBudgetInputs } from "../lib/useBudgetInputs";
import type { BudgetDraft } from "../lib/delayBudget";
import PredictionQuality from "./PredictionQuality";
import JointRiskPanel from "./JointRiskPanel";
import type { Forecast, Intelligence, JointCase, JointRisk } from "../types/finance";
import type { WorkspacePage } from "./workspaceNavigation";
import type { InsightView, RiskReview } from "./useSectionNavigation";
import PaymentActions from "./PaymentActions";
import RiskChart from "./charts/RiskChart";
import ExpenseChart from "./charts/ExpenseChart";
import "./Insights.css";

type Totals = { inflow: number; outflow: number; count: number };
type Category = { name: string; amount: number };
type Period = {
  period_start: string; period_end: string; previous_start: string; previous_end: string;
  current: Totals; previous: Totals; categories: Category[];
  buckets: (Totals & { start: string; end: string })[];
};
export type Receipt = {
  id: number; name: string; due: string; expected: string; outstanding: number;
  days_until_due: number; can_estimate: boolean;
};
type Receipts = {
  outstanding: number; overdue: number; due_soon: number; dated_count: number; pending: Receipt[];
  history: { name: string; paid: number; late: number; late_days: number }[];
};
type Report = {
  as_of: string; periods: Record<number, Period>; receipts: Receipts;
  monthly: (Totals & { month: string; categories: Category[] })[];
  unusual: { id: number; category: string; date: string; amount: number; median: number }[];
};
export type Risk = { tracking_unavailable?: "migration_required" } & ((Omit<Intelligence, "data_source"> & { status?: "estimated"; limitations?: string })
  | { status: "insufficient_data"; joint?: JointRisk | null; history_count: number; reason: string });
type Navigate = (page: WorkspacePage, query?: Query) => void;
const views = { "Payment risk": ShieldQuestion, "Budget planner": Wallet, Customers: Users, "Cash flow": ChartColumn };
type View = keyof typeof views;

export default function Insights({ token = "", orgId, revision = 0, writable = false, dark, onNavigate, view, setView, reviewPayment, createBudget }: {
  createBudget?: (draft:BudgetDraft, saved:()=>void)=>void;
  view: InsightView; setView: (view: InsightView) => void; reviewPayment: (item: RiskReview) => void;
  token?: string; orgId?: number; revision?: number; writable?: boolean; dark: boolean; onNavigate: Navigate;
}) {
  const inputs = useBudgetInputs();
  const [choice, choose] = useState<JointCase>();
  const [selected, select] = useState<number>();
  const [days, setDays] = useState(30);
  const [retry, setRetry] = useState(1);
  const [horizon, setHorizon] = useState(30);
  const [runs, setRuns] = useState(0);
  const path = orgId ? "/workspaces/" + orgId : "/demo";
  const report = useReport<Report>(token, path + "/insights", revision, retry);
  const risk = useReport<Risk>(token, path + (orgId ? "/risk-intelligence" : "/intelligence"), revision, runs + 1, runs > 0 && !!orgId && writable, true);
  const schedule = useReport<Forecast>(token, path + "/forecast", revision, retry);
  if (!report) return <Skeleton kind="insights" label="Loading business insights…"/>;
  const data = report.data;
  if (!data) return <div className="ws-alert" role="alert">Couldn’t load insights.
    <button className="ws-link" onClick={() => setRetry(n => n + 1)}>Try again</button></div>;

  const analysis = risk?.data;
  const model = analysis && analysis.status !== "insufficient_data" ? analysis : undefined;
  const reports: InsightView[] = ["Payment risk"];
  if (model) reports.push("By customer");
  if (analysis?.joint) reports.push("Combined delays");
  if (model) reports.push("Cash scenarios", "Prediction quality");
  const riskView = view !== "Cash flow" && view !== "Customers" && view !== "Budget planner";
  const overview = riskView && (!reports.includes(view) || view === "Payment risk");
  const overdue = data.receipts.pending.filter(p => p.days_until_due < 0).length;
  function openPayments(name: string, status: "pending" | "received") {
    onNavigate("expected-payments", customerQuery(name, status));
  }
  return <div className="insights">
    <div className="ins-tools">
      <PillGroup className="ins-options" label="Insight sections">
        {(Object.keys(views) as View[]).map(label => {
          const Icon = views[label];
          return <button key={label} aria-pressed={label === "Payment risk" ? riskView : view === label} onClick={() => setView(label)}>
            <Icon size={16}/>{label}{label === "Customers" && overdue > 0 && <b aria-label={overdue + " overdue"}>{overdue}</b>}
          </button>;
        })}
      </PillGroup>
      {view === "Cash flow" ? <PillGroup className="ins-options" label="Time period">
        {[7, 30, 90].map(n => <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{n} days</button>)}
      </PillGroup> : <div className="ws-actions"><span className="ws-help">{orgId ? "As of " : "Fictional data · "}{formatDate(data.as_of)}</span>
        {riskView && orgId && <ProgressButton className="ws-secondary" busy={!risk || risk.refreshing} pending="Analysing…" onClick={() => setRuns(n => n + 1)}>
          {runs ? "Run again" : "Run analysis"}</ProgressButton>}</div>}
    </div>
    <div hidden={view !== "Cash flow"}>
      <CashFlow key={days} period={data.periods[days]} data={data} dark={dark} navigate={onNavigate}/>
    </div>
    <div hidden={view !== "Customers"}>
      <Customers receipts={data.receipts} open={openPayments}/>
    </div>
    {(riskView || view === "Budget planner") && <section className="ins-stack">
      {riskView && reports.length > 1 && <PillGroup className="dp-nav" label="Payment reports">
        {reports.map(id => <button key={id} aria-pressed={id === "Payment risk" ? overview : view === id}
          onClick={() => setView(id)}>{id === "Payment risk" ? "At a glance" : id}</button>)}
      </PillGroup>}
      {analysis?.tracking_unavailable === "migration_required" && <p className="ws-alert" role="status">
        <strong>Preview only · Tracking unavailable</strong> Back up the database and apply the Iteration 5 migration (c518af09e326) to save models and track predictions.
      </p>}
      {(!risk || (!schedule && (overview || view === "Budget planner"))) &&
        <Skeleton kind="insights" label="Testing payment dates against your bills…"/>}
      {risk?.error && <p role="alert">{risk.error} Fixed delay tests remain available. <button className="ws-link" onClick={() => setRuns(n => n + 1)}>Try again</button></p>}
      {analysis?.status === "insufficient_data" && <div className="dp-history">
        <strong>Using fixed delays · {data.receipts.dated_count} dated receipts</strong>
        <details><summary>How do I unlock customer predictions?</summary>
          <p>{analysis.reason}</p>
          {data.receipts.dated_count < 30 && <progress max={30} value={data.receipts.dated_count} aria-label="Minimum payment history"/>}
          <p>Record issue, due and actual receipt dates for at least 30 payments, including both late and on-time outcomes across different dates.</p>
          <div className="ws-actions"><button className="ws-link" onClick={() => onNavigate("expected-payments")}>Review customer payments →</button>
            <button className="ws-link" onClick={() => onNavigate("Decision Lab")}>Test a delay manually →</button></div>
        </details>
      </div>}
      {(overview || view === "Budget planner") && <>
        {schedule?.error && <p role="alert">Cash schedule unavailable. <button className="ws-link" onClick={() => setRetry(n => n + 1)}>Try again</button></p>}
        {schedule?.data && risk && <DelayPlanner inputs={inputs} forecast={schedule.data} impacts={model?.impacts} risk={model}
          pending={data.receipts.pending} planner={view === "Budget planner"} create={writable && createBudget ? draft => createBudget(draft, () => {
            inputs.setCost(current => current === draft.cost ? "" : current);
          }) : undefined}
          plan={() => setView("Budget planner")} inspect={id => {
            if (model) { select(id); setView("By customer"); }
            else openPayments(data.receipts.pending.find(p => p.id === id)!.name, "pending");
          }}
          detailLabel={analysis?.joint ? "Compare delays" : model && model.payments.length ? "Check invoices" : "View forecast"}
          detail={() => analysis?.joint ? setView("Combined delays") : model && model.payments.length ? setView("By customer") : onNavigate("Forecast")}/>}
      </>}
      {view === "Combined delays" && analysis?.joint && <JointRiskPanel joint={analysis.joint} choice={choice} choose={choose}
        simulation={model?.payments.length ? model.liquidity : undefined} revision={revision} review={reviewPayment}/>}
      {view === "By customer" && model && <PaymentActions pending={data.receipts.pending} risk={model} selected={selected} select={select}
        open={name => openPayments(name, "pending")} review={reviewPayment} revision={revision}/>}
      {view === "Cash scenarios" && model && <RiskResults dark={dark} horizon={horizon} setHorizon={setHorizon} risk={model} navigate={onNavigate}/>}
      {view === "Prediction quality" && model && <PredictionQuality risk={model}/>}
      {overview && <p className="ws-help">{!orgId ? "Demo estimates use fictional payment history and assumed issue dates."
        : writable && !analysis?.tracking_unavailable ? runs && model && !risk?.refreshing ? "Tracking is active. Changes to your records refresh the analysis."
          : "Read-only preview. Run analysis to save the model and track first predictions as records change. Balances stay unchanged."
        : "Preview only. Your records stay unchanged."}</p>}
    </section>}
  </div>;
}

function Metric({ label, value, tone = "", children }: {
  label: string; value: number; tone?: string; children: ReactNode;
}) {
  return <div className="panel ins-metric"><span>{label}</span>
    <strong className={tone}>{currency(value)}</strong><div className="ws-help">{children}</div></div>;
}

function difference(value: number, previous: number) {
  const delta = Math.round((value - previous) * 100) / 100;
  if (!delta) return "No change";
  return currency(Math.abs(delta)) + (delta > 0 ? " more" : " less");
}

function CashFlow({ period, data, dark, navigate }: {
  period: Period; data: Report; dark: boolean; navigate: Navigate;
}) {
  const { current, previous, buckets } = period;
  const [index, setIndex] = useState(buckets.length - 1);
  const selected = buckets[index];
  const net = current.inflow - current.outflow;
  const max = Math.max(1, ...buckets.flatMap(b => [b.inflow, b.outflow]));
  const largest = period.categories.reduce<Category | undefined>((best, c) => !best || c.amount > best.amount ? c : best, undefined);
  const unusual = data.unusual.filter(row => row.date >= period.period_start && row.date <= period.period_end);
  function movements(type: "inflow" | "outflow", from = period.period_start, until = period.period_end) {
    navigate("transactions", { ...initialQuery("transactions"), from, until, filters: { transaction_type: type } });
  }
  function expenses(category: string, range: Pick<Period, "period_start" | "period_end"> = period) {
    navigate("transactions", expenseQuery(category, range));
  }
  return <div className="ins-stack">
    <div aria-live="polite">
      {current.count > 0 && <p className="ins-summary">
        {net > 0 ? "You received " + currency(net) + " more than you spent." :
          net < 0 ? "You spent " + currency(-net) + " more than you received." : "Receipts matched spending."}
        {largest && <> <button className="ws-link" onClick={() => expenses(largest.name)}>{largest.name}</button> accounted for {percent(largest.amount / current.outflow)} of spending.</>}
      </p>}
      <p className="ws-help">{formatDate(period.period_start)} – {formatDate(period.period_end)} · Compared with {formatDate(period.previous_start)} – {formatDate(period.previous_end)}</p>
    </div>
    <div className="ins-metrics">
      <Metric label="Money received" value={current.inflow} tone="positive">
        {difference(current.inflow, previous.inflow)}
        <button className="ws-link" onClick={() => movements("inflow")}>View receipts →</button>
      </Metric>
      <Metric label="Money spent" value={current.outflow}>
        {difference(current.outflow, previous.outflow)}
        <button className="ws-link" onClick={() => movements("outflow")}>View expenses →</button>
      </Metric>
      <Metric label="Net cash flow" value={net} tone={net < 0 ? "negative" : ""}>
        {difference(net, previous.inflow - previous.outflow)}
        <button className="ws-link" onClick={() => navigate("Forecast")}>Cash forecast →</button>
      </Metric>
    </div>
    {unusual.length > 0 && <section className="panel ins-review">
      <h2>Unusual expenses to review</h2>
      {unusual.map(row => <div key={row.id} className="ins-row">
        <div><strong>{row.category} · {currency(row.amount)}</strong>
          <p className="ws-help">{formatDate(row.date)} · Typical expense in this category (median) {currency(row.median)}</p></div>
        <button className="ws-link" onClick={() => expenses(row.category, { period_start: row.date, period_end: row.date })}>Review transactions →</button>
      </div>)}
    </section>}
    {!current.count ? <section className="panel ws-card"><h2>No transactions in this period</h2>
      <p className="ws-help">Try a longer period or record money received or spent. Balance adjustments are excluded.</p>
      <div><button className="ws-secondary" onClick={() => navigate("transactions")}>Open transactions</button></div>
    </section> : <div className="ins-charts">
      <section className="panel ws-card">
        <div><h2>Cash flow over time</h2><p className="ws-help">Select a date to see the amounts and transactions.</p></div>
        <div className="ins-key"><span>Received</span><span>Spent</span></div>
        <div className="ins-plot">
          {buckets.map((b, i) => {
            const label = formatDate(b.start) + (b.start === b.end ? "" : " – " + formatDate(b.end));
            const date = new Date(b.start + "T00:00:00");
            const description = label + " · Received " + currency(b.inflow) + " · Spent " + currency(b.outflow);
            return <button key={b.start} title={description} aria-label={description} aria-pressed={i === index} onClick={() => setIndex(i)}>
              <span><i style={{height: 100 * b.inflow / max + "%"}}/><i style={{height: 100 * b.outflow / max + "%"}}/></span>
              {date.getDate()}<small>{date.toLocaleDateString("en-IN", {month: "short"})}</small>
            </button>;
          })}
        </div>
        <div className="ins-detail" aria-live="polite">
          <strong>{formatDate(selected.start)}{selected.start !== selected.end && " – " + formatDate(selected.end)}</strong>
          <button onClick={() => movements("inflow", selected.start, selected.end)}>Received <b>{currency(selected.inflow)} →</b></button>
          <button onClick={() => movements("outflow", selected.start, selected.end)}>Spent <b>{currency(selected.outflow)} →</b></button>
          <div>Net cash flow <b>{currency(selected.inflow - selected.outflow)}</b></div>
        </div>
        <p className="ws-help">{current.count} transactions in the selected period. Opening balances and balance adjustments are excluded.</p>
      </section>
      <section className="panel ws-card">
        <div><h2>Where your money goes</h2><p className="ws-help">Select a category to see its share and open the expenses.</p></div>
        <ExpenseChart categories={period.categories} dark={dark} onView={name => expenses(name)}/>
      </section>
    </div>}
    {!!data.monthly.length && <section className="panel">
      <h2>Monthly spending</h2><p className="ws-help">All months with activity. Expand a month to review each category.</p>
      {data.monthly.map(m => {
        const first = m.month + "-01";
        const end = new Date(first + "T00:00:00Z");
        end.setUTCMonth(end.getUTCMonth() + 1, 0);
        return <details key={m.month}>
          <summary>{new Date(first + "T00:00:00").toLocaleDateString("en-IN", {month:"long", year:"numeric"})} · {currency(m.outflow)}</summary>
          <p className="ws-help">Received {currency(m.inflow)} · Net {currency(m.inflow - m.outflow)}</p>
          {m.categories.map(c => <button className="ins-entry" key={c.name}
            onClick={() => expenses(c.name, { period_start: first, period_end: end.toISOString().slice(0, 10) })}>
            {c.name}<strong>{currency(c.amount)} →</strong></button>)}
        </details>;
      })}
    </section>}
  </div>;
}

type OpenPayments = (name: string, status: "pending" | "received") => void;

function Customers({ receipts, open }: { receipts: Receipts; open: OpenPayments }) {
  const [filter, setFilter] = useState("All");
  const { pending, history, overdue } = receipts;
  const visible = pending.filter(p => filter === "All" || (filter === "Overdue"
    ? p.days_until_due < 0 : p.days_until_due >= 0 && p.days_until_due <= 7));
  return <div className="ins-stack">
    <div className="ins-metrics">
      <Metric label="Still to collect" value={receipts.outstanding}>{pending.length} open {pending.length === 1 ? "payment" : "payments"} · Partial receipts deducted</Metric>
      <Metric label="Overdue" value={overdue} tone={overdue ? "negative" : ""}>
        {overdue ? "Check the oldest unpaid items first." : "No past-due payments."}
      </Metric>
      <Metric label="Due soon" value={receipts.due_soon}>Today through the next 7 days</Metric>
    </div>
    <section className="panel">
      <div className="ins-tools"><h2>Who owes you money?</h2>
        <PillGroup className="ins-options" label="Payments by due date">
          {["All", "Overdue", "Due soon"].map(f =>
            <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>)}
        </PillGroup>
      </div>
      <p className="ws-help">{visible.length ? "Earliest due first. Select a customer to open their pending payments." :
        filter === "All" ? "Add an expected payment in Customer payments to track its due date." : "No payments in this group."}</p>
      {visible.map(p => <button className="ins-entry" key={p.id} onClick={() => open(p.name, "pending")}>
        <span><strong>{p.name}</strong>
          <small>Due {formatDate(p.due)}{p.due !== p.expected && " · Expected " + formatDate(p.expected)}</small></span>
        <span><strong>{currency(p.outstanding)} →</strong>
          <small className={p.days_until_due < 0 ? "negative" : ""}>
            {p.days_until_due === -1 ? "1 day overdue" : p.days_until_due < 0 ? -p.days_until_due + " days overdue" :
              p.days_until_due === 0 ? "Due today" : p.days_until_due === 1 ? "Due tomorrow" : "Due in " + p.days_until_due + " days"}
          </small></span>
      </button>)}
    </section>
    <section className="panel">
      <h2>How often do customers pay on time?</h2>
      <p className="ws-help">{history.length ? "All fully received payments, grouped by customer name. Average delay counts late payments only." :
        "Mark an invoice as received with its actual receipt date to start a payment history."}</p>
      {history.map(h => <button className="ins-entry" key={h.name} onClick={() => open(h.name, "received")}>
        <span><strong>{h.name}</strong><small>{h.paid - h.late} of {h.paid} on time</small></span>
        <span><strong>{h.late} late →</strong>{h.late > 0 && <small>Average delay {(h.late_days / h.late).toFixed(1)} days</small>}</span>
      </button>)}
    </section>
  </div>;
}

const percent = (n: number) => (100 * n).toFixed(1) + "%";
function RiskResults({ risk, navigate, horizon, setHorizon, dark }: {
  dark: boolean; horizon: number; setHorizon: (days: number) => void;
  risk: Exclude<Risk, { status: "insufficient_data" }>; navigate: Navigate;
}) {
  const { liquidity } = risk;
  const windowRisk = liquidity.horizons[String(horizon)] ?? liquidity;
  return <>
    <section id="risk-simulation" tabIndex={-1} className="panel ws-card">
      <div className="ins-tools">
        <h2>Cash shortage scenarios</h2>
        <PillGroup className="ins-options" label="Risk horizon">
          {[7, 30, 60, 0].map(n => <button key={n} aria-pressed={horizon === n} onClick={() => setHorizon(n)}>
            {n ? n + " days" : "All dates"}
          </button>)}
        </PillGroup>
      </div>
      <div className="ins-charts">
        <div className="ins-detail"><strong className={windowRisk.shortfall_probability ? "negative" : "positive"}>{percent(windowRisk.shortfall_probability)} with a cash shortage</strong>
          <p className="ws-help">Cash dropped below zero in {Math.round(windowRisk.shortfall_probability * liquidity.simulations)} of {liquidity.simulations} simulations.</p>
        </div>
        <div className="ins-detail"><strong>{currency(windowRisk.funding_gap_p90)} funding gap</strong>
          <p className="ws-help">In about 9 out of 10 scenarios, the largest cash shortage was this amount or less.</p>
        </div>
      </div>
      {horizon > 0 && <RiskChart days={horizon} timeline={liquidity.timeline} dark={dark}/>}
      <div className="ins-row" aria-live="polite">
        <span>{horizon ? "Typical closing cash after " + horizon + " days" : "Closing cash after all payments"}</span>
        <strong>{currency(windowRisk.closing_balance_p50)}</strong>
      </div>
      {horizon > 0 && <p className="ws-help">The middle 80% of simulated closing balances range from {currency(windowRisk.closing_balance_p10)} to {currency(windowRisk.closing_balance_p90)}.
        Receipts arriving after day {horizon} are excluded from this balance.</p>}
      <p className="ws-help">Scenarios assume independent delays and eventual collection. Receipts count before bills on the same day.</p>
      <div className="ws-actions">
        <button className="ws-primary" onClick={() => navigate("Decision Lab")}>Test custom delays <ArrowRight size={16}/></button>
        <button className="ws-secondary" onClick={() => navigate("Forecast")}>Open cash forecast</button>
      </div>
    </section>

  </>;
}
