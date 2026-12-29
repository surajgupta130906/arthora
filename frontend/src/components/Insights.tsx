import { useEffect, useState, type ReactNode } from "react";
import { ArrowRight, ChartColumn, Users, ShieldQuestion } from "lucide-react";
import axios from "axios";
import { riskFailure } from "../lib/riskError";
import { workspaceClient } from "../services/workspaceApi";
import { currency, formatDate } from "../lib/format";
import { customerQuery, expenseQuery, initialQuery, type Query } from "../lib/recordQuery";
import type { Intelligence } from "../types/finance";
import type { WorkspacePage } from "./workspaceNavigation";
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
type Receipt = {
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
type Risk = { tracking_unavailable?: "migration_required" } & ((Omit<Intelligence, "data_source"> & { status?: "estimated"; limitations?: string })
  | { status: "insufficient_data"; history_count: number; reason: string });
type Navigate = (page: WorkspacePage, query?: Query) => void;
const views = { "Cash flow": ChartColumn, Customers: Users, "Payment risk": ShieldQuestion };
type View = keyof typeof views;

function useReport<T>(token: string, path: string, revision: number, request: number, track = false) {
  const [result, setResult] = useState<{ path: string; revision: number; request: number; data?: T; error?: string }>();
  useEffect(() => {
    if (!request) return;
    const controller = new AbortController();
    const key = { path, revision, request };
    workspaceClient(token).request<T>({ url: path, method: track ? "post" : "get", signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setResult({ ...key, data }); })
      .catch(error => {
        if (controller.signal.aborted) return;
        const failure = axios.isAxiosError(error)
          ? riskFailure(error.response?.status, error.code, error.response?.headers["x-risk-error"])
          : "Unable to read the analysis response.";
        setResult({ ...key, error: failure });
      });
    return () => controller.abort();
  }, [token, path, revision, request, track]);
  return result?.path === path && result.revision === revision && result.request === request ? result : undefined;
}

export default function Insights({ token = "", orgId, revision = 0, writable = false, dark, onNavigate }: {
  token?: string; orgId?: number; revision?: number; writable?: boolean; dark: boolean; onNavigate: Navigate;
}) {
  const [view, setView] = useState<View>("Cash flow");
  const [days, setDays] = useState(30);
  const [retry, setRetry] = useState(1);
  const [horizon, setHorizon] = useState(30);
  const [runs, setRuns] = useState(orgId ? 0 : 1);
  const path = orgId ? "/workspaces/" + orgId : "/demo";
  const report = useReport<Report>(token, path + "/insights", revision, retry);
  const risk = useReport<Risk>(token, path + (orgId ? "/risk-intelligence" : "/intelligence"), revision, runs, !!orgId && writable);
  if (!report) return <p role="status">Loading business insights…</p>;
  const data = report.data;
  if (!data) return <div className="ws-alert" role="alert">Couldn’t load insights.
    <button className="ws-link" onClick={() => setRetry(n => n + 1)}>Try again</button></div>;

  const overdue = data.receipts.pending.filter(p => p.days_until_due < 0).length;
  function openPayments(name: string, status: "pending" | "received") {
    onNavigate("expected-payments", customerQuery(name, status));
  }
  return <div className="insights">
    <div className="ins-tools">
      <div className="ins-options" role="group" aria-label="Insight sections">
        {(Object.keys(views) as View[]).map(label => {
          const Icon = views[label];
          return <button key={label} aria-pressed={view === label} onClick={() => setView(label)}>
            <Icon size={16}/>{label}{label === "Customers" && overdue > 0 && <b aria-label={overdue + " overdue"}>{overdue}</b>}
          </button>;
        })}
      </div>
      {view === "Cash flow" ? <div className="ins-options" role="group" aria-label="Time period">
        {[7, 30, 90].map(n => <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{n} days</button>)}
      </div> : <span className="ws-help">As of {formatDate(data.as_of)}</span>}
    </div>
    <div hidden={view !== "Cash flow"}>
      <CashFlow key={days} period={data.periods[days]} data={data} dark={dark} navigate={onNavigate}/>
    </div>
    <div hidden={view !== "Customers"}>
      <Customers receipts={data.receipts} open={openPayments}/>
    </div>
    {view === "Payment risk" && <section className="ins-stack">
      <div className="panel ws-card">
        <div className="ins-tools">
          <div><h2>Could late payments leave you short?</h2>
            <p className="ws-help">{orgId ? "Test payment delays against your current cash and scheduled bills." :
              "Demo estimates use fictional payment history and assumed issue dates."}</p></div>
          {orgId && <button className="ws-primary" disabled={!!runs && !risk} onClick={() => setRuns(n => n + 1)}>
            {runs && !risk ? "Analysing…" : risk?.data?.status === "estimated" ? "Run again" : "Run analysis"}</button>}
        </div>
        {orgId && <div>
          <strong>{data.receipts.dated_count} dated receipts · Minimum 30</strong>
          {data.receipts.dated_count < 30 && <progress max={30} value={data.receipts.dated_count} aria-label="Minimum payment history"/>}
          <p className="ws-help">Record the invoice issue date, due date and actual receipt date. The model needs both late and on-time payments across different dates.</p>
          {writable && !risk?.data?.tracking_unavailable && <p className="ws-help">Running analysis saves the model and tracks first predictions as your records change. Your balances stay unchanged.</p>}
        </div>}
        {runs > 0 && !risk && <p role="status">Testing different payment dates…</p>}
        {risk?.data?.tracking_unavailable === "migration_required" && <p className="ws-alert" role="status">
          <strong>Preview only · Tracking unavailable</strong> The risk tables are missing. Back up the database and
          apply the Iteration 5 migration (c518af09e326) to save models and track predictions.
        </p>}
        {risk && !risk.data && <p role="alert">{risk.error} <button className="ws-link" onClick={() => setRuns(n => n + 1)}>Try again</button></p>}
        {risk?.data?.status === "insufficient_data" && <p role="status">{risk.data.reason}</p>}
        {(!risk?.data || risk.data.status === "insufficient_data") && <div className="ws-actions"><button className="ws-secondary" onClick={() => onNavigate("expected-payments")}>Review customer payments</button>
          <button className="ws-link" onClick={() => onNavigate("Decision Lab")}>Test a delay manually →</button></div>}
      </div>
      {risk?.data && risk.data.status !== "insufficient_data" &&
        <RiskResults dark={dark} horizon={horizon} setHorizon={setHorizon} risk={risk.data} pending={data.receipts.pending} navigate={onNavigate} open={openPayments}/>}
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
        <div className="ins-options" role="group" aria-label="Payments by due date">
          {["All", "Overdue", "Due soon"].map(f =>
            <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>)}
        </div>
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
function RiskResults({ risk, pending, navigate, open, horizon, setHorizon, dark }: {
  dark: boolean; horizon: number; setHorizon: (days: number) => void;
  risk: Exclude<Risk, { status: "insufficient_data" }>; pending: Receipt[]; navigate: Navigate; open: OpenPayments;
}) {
  const { liquidity, evaluation, registry, monitoring, quality } = risk;
  const windowRisk = liquidity.horizons[String(horizon)] ?? liquidity;
  const baseline = evaluation.selected_model === "customer-baseline-v1";
  const scores = new Map(risk.payments.map(s => [s.payment_id, s]));
  return <>
    <section className="panel ws-card">
      <div className="ins-tools">
        <h2>Cash shortage scenarios</h2>
        <div className="ins-options" role="group" aria-label="Risk horizon">
          {[7, 30, 60, 0].map(n => <button key={n} aria-pressed={horizon === n} onClick={() => setHorizon(n)}>
            {n ? n + " days" : "All dates"}
          </button>)}
        </div>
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
        <button className="ws-primary" onClick={() => navigate("Decision Lab")}>Test a delay in Decision Lab <ArrowRight size={16}/></button>
        <button className="ws-secondary" onClick={() => navigate("Forecast")}>Open cash forecast</button>
      </div>
    </section>
    <section className="panel">
      <h2>Which payments could be late?</h2>
      <p className="ws-help">{pending.length ? "Estimates use payment history. Overdue labels use the actual due date." : "No pending payments to assess."}</p>
      {quality && <p className="ws-help">Scored {quality.scored} of {quality.pending} pending payments using {quality.history_count} dated receipts.
        {Object.values(quality.excluded).some(n => n > 0) && <> Across all payments, {quality.excluded.missing_dates} lack dates, {quality.excluded.future} have future issue or receipt dates and {quality.excluded.invalid} have invalid details.</>}</p>}
      {pending.map(p => {
        const score = scores.get(p.id);
        return <button className="ins-entry" key={p.id} onClick={() => open(p.name, "pending")}>
          <span><strong>{p.name} · {currency(p.outstanding)}</strong><small>Due {formatDate(p.due)} →</small></span>
          {p.days_until_due < 0 ? <strong className="negative">Already overdue</strong> : score ?
            <span><strong>{percent(score.late_probability)} chance of delay</strong>
              <span aria-hidden="true" className="risk-scale"><i style={{width: percent(score.late_probability)}}/></span>
              <small>{score.estimated_days_if_late.toFixed(1)} days if late · {score.history_count ? percent(score.prior_late_rate) + " late across " + score.history_count + " receipts before issue" : "No customer receipts before issue"}</small>
            </span> : <span>No estimate<small>{p.can_estimate ? "Review payment details" : "Check the invoice issue date"}</small></span>}
        </button>;
      })}
    </section>
    <section className="panel ws-card">
      <div className="ins-tools">
        <h2>Prediction quality</h2>
        {registry && <span className="ws-help">{registry.version} · {registry.id ?
          "Model #" + registry.id + " · " + formatDate(registry.trained_on!) : "Unsaved preview"}</span>}
      </div>
      <p>{baseline ? "Using customer payment history, with the business average for new customers." :
        "Using a " + (evaluation.calibrated ? "calibrated " : "") + "logistic model of invoice terms, value and past payments."}</p>
      {evaluation.limited_validation && <p className="ws-help">Too few varied examples to compare methods reliably. Using the simpler estimate.</p>}
      {evaluation.selected_brier > evaluation.baseline_brier && <p className="ws-alert">The simpler method performed better on the final test. Treat these estimates with caution.</p>}
      <div className="ins-row"><span>Independent historical test</span><strong>{evaluation.test_count} receipts</strong></div>
      <div className="ins-row"><span>Average error on late payments</span>
        <strong>{evaluation.late_days_mae == null ? "No late examples" : evaluation.late_days_mae.toFixed(1) + " days"}</strong></div>
      {monitoring && <>
        <div className="ins-row"><span>Tracked predictions across versions</span>
          <strong>{monitoring.evaluated} checked · {monitoring.waiting} awaiting payment</strong></div>
        {monitoring.review && <p className="ws-alert">Tracked results favour the simple estimate. Review payment details and compare scenarios before making commitments.</p>}
        {monitoring.brier == null ? <p className="ws-help">Tracking compares the first saved estimate with payments received on a later day.</p> :
          <p className="ws-help">Tracked probability error {monitoring.brier.toFixed(3)} · customer baseline {monitoring.baseline_brier?.toFixed(3)}.
            {monitoring.late_days_mae != null && " Late payments differed by " + monitoring.late_days_mae.toFixed(1) + " days on average."}</p>}
        {monitoring.excluded > 0 && <p className="ws-help">{monitoring.excluded} tracked records excluded after changes, removal or same-day settlement.</p>}
      </>}
      <details><summary>How were the estimates tested?</summary>
        <p className="ws-help">Training used {evaluation.train_count} receipts, calibration used {evaluation.calibration_count} and method selection used {evaluation.validation_count}.
          {" "}{evaluation.excluded_count} were left out at date boundaries. The final test used invoices issued from {formatDate(evaluation.cutoff)}.</p>
        <div className="ins-row"><span>Selected probability error</span><strong>{evaluation.selected_brier.toFixed(3)}</strong></div>
        <div className="ins-row"><span>Logistic model / customer baseline</span><strong>{evaluation.brier.toFixed(3)} / {evaluation.baseline_brier.toFixed(3)}</strong></div>
        <p className="ws-help">The Brier score measures probability error. Lower is better. Delay length uses {evaluation.days_method === "ridge" ? "ridge regression" : "the average historical delay"} and was tested on {evaluation.late_count} late receipts.</p>
        {risk.limitations && <p className="ws-help">{risk.limitations}</p>}
      </details>
    </section>
  </>;
}
