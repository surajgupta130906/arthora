import { PillGroup } from "./MotionControls";
import { useState, type ReactNode } from "react";
import { ArrowDownLeft, ArrowRight, ArrowUpRight, CalendarDays, ChartNoAxesCombined, ChevronRight,
  CircleCheck, FlaskConical, Landmark, ReceiptText, ShieldQuestion, TriangleAlert, Wallet } from "lucide-react";
import type { Dashboard, Forecast } from "../types/finance";
import { currency, formatDate } from "../lib/format";
import { expenseQuery, initialQuery, type Query } from "../lib/recordQuery";
import type { WorkspacePage } from "./workspaceNavigation";
import CashFlowChart from "./charts/CashFlowChart";
import ExpenseChart from "./charts/ExpenseChart";

type Go = (page: WorkspacePage, query?: Query) => void;

export function WorkspaceHeading({ title, date, risk, children }: { title?: string; date: string; risk: () => void; children?: ReactNode }) {
  return <section className={"page-heading section-heading" + (title ? "" : " overview-heading")}>
    <div><h1>{title || "Cash overview"}</h1>{!title && <span className="date-label"><CalendarDays size={15}/>{formatDate(date)}</span>}</div>
    {children}
    {!title && <button className="ws-primary" onClick={risk}><ShieldQuestion size={17}/> Payment risk <ArrowRight size={15}/></button>}
  </section>;
}

export function CashSchedule({ forecast, go }: { forecast: Forecast; go: Go }) {
  const [filter, setFilter] = useState("All");
  const [expanded, expand] = useState(false);
  const events = forecast.timeline.filter(e => filter === "All" || (filter === "Bills" ? e.type === "outflow" : e.type === "inflow"));
  return <section className="panel schedule">
    <div className="ins-tools"><h2>Cash timeline</h2>
      <PillGroup className="ins-options" label="Timeline filters">
        {["All", "Receipts", "Bills"].map(name => <button key={name} aria-pressed={name === filter}
          onClick={() => {setFilter(name); expand(false);}}>{name}</button>)}
      </PillGroup>
    </div>
    {!events.length && <p className="ws-help">No {filter === "All" ? "cash movements" : filter.toLowerCase()} scheduled.</p>}
    {events.slice(0, expanded ? events.length : 5).map(event => {
      const incoming = event.type === "inflow";
      const kind = incoming ? "expected-payments" : "budgets";
      return <button key={event.event_id} className="schedule-row" onClick={() =>
        go(kind, { ...initialQuery(kind), filters: {id: String(Math.abs(event.event_id))} })}>
        <span className={incoming ? "in" : "out"}>{incoming ? <ArrowDownLeft size={18}/> : <ArrowUpRight size={18}/>}</span>
        <span>{event.name}<small>{formatDate(event.date)} · {incoming ? "Receipt" : "Bill"}</small></span>
        <span>{incoming ? "+" : "−"}{currency(event.amount)}<small className={Number(event.projected_balance) < 0 ? "negative" : ""}>Balance {currency(event.projected_balance)}</small></span>
        <ChevronRight size={16}/>
      </button>;
    })}
    {events.length > 5 && <button className="ws-link" onClick={() => expand(!expanded)}>
      {expanded ? "Show fewer" : "Show all " + events.length + " scheduled items"}</button>}
  </section>;
}

export function Overview({ dashboard: d, forecast, dark, go, demo = false }: {
  dashboard: Dashboard; forecast: Forecast; dark: boolean; go: Go; demo?: boolean;
}) {
  const next = (type: "inflow" | "outflow") => {
    const match = forecast.timeline.find(e => e.type === type);
    return match ? "Next · " + formatDate(match.date) : "None scheduled";
  };
  const cards = [
    { label: "Available cash", value: d.available_cash, icon: Wallet, detail: d.accounts.length + (d.accounts.length === 1 ? " cash account" : " cash accounts"),
      open: () => go("accounts", initialQuery("accounts")) },
    { label: "Expected receipts", value: d.expected_inflow, icon: ArrowDownLeft, detail: next("inflow"),
      open: () => go("expected-payments", {...initialQuery("expected-payments"), sort:"oldest", filters:{status:"pending"}}) },
    { label: "Planned bills", value: d.planned_expenses, icon: ArrowUpRight, detail: next("outflow"),
      open: () => go("budgets", {...initialQuery("budgets"), filters:{status:"planned"}}) },
    { label: "Projected balance", value: d.projected_balance, icon: ChartNoAxesCombined, detail: "After scheduled activity", open: () => go("Forecast") },
  ];
  const gap = Number(forecast.maximum_funding_gap);
  return <>
    <div className="summary-cards">
      {cards.map(({label, value, icon: Icon, detail, open}) => <button className="summary-card" key={label} onClick={open}>
        <span><i><Icon size={18}/></i>{label}<ChevronRight size={15}/></span>
        <strong>{currency(value)}</strong><small>{detail}</small>
      </button>)}
    </div>
    <div className={"coverage " + (gap ? "caution" : "")}>
      {gap ? <TriangleAlert size={19}/> : <CircleCheck size={19}/>}
      <span>{gap ? <>Cash may fall short by <b>{currency(gap)}</b>{forecast.first_shortage_date && " from " + formatDate(forecast.first_shortage_date)}.</>
        : forecast.timeline.length ? <>Scheduled bills are covered. Lowest projected balance <b>{currency(forecast.minimum_balance)}</b></>
        : "Add a customer payment or bill to start forecasting."}</span>
      <button className="ws-link" onClick={() => go("Decision Lab")}><FlaskConical size={16}/> Test a delay <ArrowRight size={15}/></button>
    </div>
    <div className="analytics-grid overview-charts">
      <section className="panel">
        <div className="panel-heading"><h2>Cash forecast</h2>
          <button className="ws-link" onClick={() => go("Forecast")}>Full forecast <ArrowUpRight size={15}/></button></div>
        <CashFlowChart forecast={forecast} dark={dark}/>
      </section>
      <section className="panel">
        <div className="panel-heading"><h2>Spending by category</h2><small>Last 30 days</small></div>
        <ExpenseChart categories={d.expense_categories} dark={dark}
          onView={name => go("transactions", expenseQuery(name, d))}/>
      </section>
    </div>
    <div className="overview-lower">
      <CashSchedule forecast={forecast} go={go}/>
      <div>
        <section className="panel">
          <div className="panel-heading"><h2>Cash accounts</h2><button className="ws-link" onClick={cards[0].open}>View all <ArrowUpRight size={14}/></button></div>
          {!d.accounts.length && <p className="ws-help">No accounts yet.</p>}
          {d.accounts.map(a => <button className="summary-line" key={a.id}
            onClick={() => go("accounts",{ ...initialQuery("accounts"), filters: { id: String(a.id) } })}>
            <Landmark size={16}/><span>{a.name}</span><strong className={Number(a.balance) < 0 ? "negative" : ""}>{currency(a.balance)}</strong>
          </button>)}
        </section>
        <section className="panel">
          <div className="panel-heading"><h2>Cash movement</h2><small>Last 30 days</small></div>
          {([["Received", d.total_inflow, "inflow"], ["Spent", d.total_outflow, "outflow"], ["Net change", d.net_cash_flow, ""]] as const)
            .map(([label, amount, type]) => <button className="summary-line" key={label}
              onClick={() => go("transactions", { ...initialQuery("transactions"), from: d.period_start,
                until: d.period_end, filters: {transaction_type: type} })}>
              <span>{label}</span><strong>{currency(amount)}</strong><ChevronRight size={14}/>
            </button>)}
        </section>
      </div>
    </div>
    <div className="ws-actions">
      <button className="ws-primary" onClick={() => go("transactions")}><ReceiptText size={16}/>{demo ? "View transactions" : "Record a transaction"}</button>
      <button className="ws-secondary" onClick={() => go("expected-payments")}>{demo ? "View receipts" : "Manage receipts"}</button>
      <button className="ws-secondary" onClick={() => go("budgets")}>{demo ? "View bills" : "Manage bills"}</button>
    </div>
  </>;
}
