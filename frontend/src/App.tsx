import { useEffect, useState } from "react";

import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  ArrowRight,
  LayoutDashboard,
  ArrowLeftRight,
  Wallet,
  ChartPie,
  ChartNoAxesCombined,
  FlaskConical,
  Sun,
  Moon,
  Menu,
  X,
  ShieldCheck,
  TriangleAlert,
  RefreshCw,
  Landmark,
  CalendarDays,
  Layers3,
} from "lucide-react";

import { financeApi } from "./services/api";
import { currency, formatDate } from "./lib/format";

import WorkspaceApp from "./components/WorkspaceApp";
import IntelligencePanel from "./components/IntelligencePanel";
import CashFlowChart from "./components/charts/CashFlowChart";
import ExpenseChart from "./components/charts/ExpenseChart";

import type {
  Dashboard,
  Transaction,
  ExpectedPayment,
  BudgetItem,
  Forecast,
  MultipleDelayScenario,
} from "./types/finance";

import "./App.css";

type Page =
  | "Overview"
  | "Transactions"
  | "Expected Payments"
  | "Budgets"
  | "Forecast"
  | "Decision Lab";

const navigation = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "Transactions", icon: ArrowLeftRight },
  { name: "Expected Payments", icon: Wallet },
  { name: "Budgets", icon: ChartPie },
  { name: "Forecast", icon: ChartNoAxesCombined },
  { name: "Decision Lab", icon: FlaskConical },
] as const;

interface Workspace {
  dashboard: Dashboard;
  transactions: Transaction[];
  payments: ExpectedPayment[];
  budgets: BudgetItem[];
  forecast: Forecast;
}

function MetricCard({
  label,
  value,
  detail,
  positive = false,
}: {
  label: string;
  value: string;
  detail: string;
  positive?: boolean;
}) {
  return (
    <article className="metric-card">
      <div className="metric-label">
        {label}
        <ArrowUpRight size={16} />
      </div>

      <h2>{value}</h2>

      <p className={positive ? "positive" : "muted"}>
        {detail}
      </p>
    </article>
  );
}

export default function App() {
  const [workspaceMode, setWorkspaceMode] = useState(false);
  const [entered, setEntered] = useState(false);
  const [dark, setDark] = useState(
    () => localStorage.getItem("theme") !== "light"
  );

  const [page, setPage] = useState<Page>("Overview");
  const [mobileMenu, setMobileMenu] = useState(false);

  const [workspace, setWorkspace] =
    useState<Workspace | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [delays, setDelays] =
  useState<Record<number, number>>({});

  const [scenario, setScenario] =
  useState<MultipleDelayScenario | null>(null);
  const [simulating, setSimulating] = useState(false);
  const [scenarioError, setScenarioError] = useState("");

  const [filter, setFilter] = useState("all");

  useEffect(() => {
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);

  async function loadWorkspace() {
    setLoading(true);
    setError("");

    try {
      const [
        dashboard,
        transactions,
        payments,
        budgets,
        forecast,
      ] = await Promise.all([
        financeApi.dashboard(),
        financeApi.transactions(),
        financeApi.payments(),
        financeApi.budgets(),
        financeApi.forecast(),
      ]);

      setWorkspace({
        dashboard,
        transactions,
        payments,
        budgets,
        forecast,
      });

      setDelays(
       Object.fromEntries(
          payments
            .filter((p) => p.status === "pending")
            .map((p) => [p.id, 0])
       )
      );

      setScenario(null);
      setScenarioError("");
    } catch {
      setError(
        "Unable to load the workspace. Check the backend connection and try again."
      );
    } finally {
      setLoading(false);
    }
  }

  async function enterDemo() {
    setEntered(true);
    await loadWorkspace();
  }

  async function runSimulation() {
  if (!workspace || simulating) return;

  const adjustments = workspace.payments
    .filter((payment) => payment.status === "pending")
    .map((payment) => ({
      payment_id: payment.id,
      delay_days: delays[payment.id] ?? 0,
    }));

  if (adjustments.length === 0) {
    setScenarioError("No upcoming payments to simulate.");
    return;
  }

  setSimulating(true);
  setScenarioError("");
  setScenario(null);

  try {
    const result = await financeApi.simulateDelays(
      adjustments
    );

    setScenario(result);
  } catch {
    setScenarioError(
      "Unable to calculate the impact. Please try again."
    );
  } finally {
    setSimulating(false);
  }
 }
  function navigate(nextPage: Page) {
    setPage(nextPage);
    setMobileMenu(false);
  }

  function toggleTheme() {
    setDark((current) => !current);
  }

  if (workspaceMode) {
    return <div className={`application ${dark ? "dark" : "light"}`}>
      <WorkspaceApp onBack={() => setWorkspaceMode(false)} />
    </div>;
  }

  if (!entered) {
    return (
      <div className={`application ${dark ? "dark" : "light"}`}>
        <div className="landing">

          <header className="landing-nav">
            <div className="brand">
              <Activity size={29} />
              ARTHORA
            </div>

            <div className="header-actions">
              <button
                className="icon-button"
                onClick={toggleTheme}
                aria-label="Toggle theme"
              >
                {dark ? <Sun size={19} /> : <Moon size={19} />}
              </button>

              <button
                className="primary-button"
                onClick={enterDemo}
              >
                Explore demo <ArrowRight size={16} />
              </button>
            </div>
          </header>

          <section className="hero">
            <div className="hero-glow" />

            <div className="eyebrow">
              <span className="live-dot" />
              FINANCIAL INTELLIGENCE FOR SMEs
            </div>

            <h1>
              See beyond
              <br />
              <span>the balance.</span>
            </h1>

            <p>
              Know how much money your business has, what payments are coming in, and whether you can cover upcoming expenses — even when customers pay late.
            </p>

            <button className="text-button" onClick={() => setWorkspaceMode(true)}>
              Open business workspace <ArrowRight size={16} />
            </button>
            <button
              className="primary-button hero-button"
              onClick={enterDemo}
            >
              Launch interactive demo
              <ArrowRight size={20} />
            </button>

            <small className="muted">
              No registration required · Fictional business data
            </small>
          </section>

          <section className="feature-grid">
            {[
              {
                icon: ChartNoAxesCombined,
                title: "Understand tomorrow",
                description:
                  "Explore projected cash balances and upcoming financial obligations.",
              },
              {
                icon: FlaskConical,
                title: "Simulate uncertainty",
                description:
                  "Discover how delayed customer payments affect business liquidity.",
              },
              {
                icon: Layers3,
                title: "Plan with clarity",
                description:
                  "Bring cash, expected receipts and planned expenditure into one workspace.",
              },
            ].map((feature) => (
              <article
                className="feature-card"
                key={feature.title}
              >
                <feature.icon size={27} />
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </article>
            ))}
          </section>

          <footer className="landing-footer">
            <span>ARTHORA · Financial Intelligence</span>
            <span>Interactive prototype · v0.1.0</span>
          </footer>
        </div>
      </div>
    );
  }

  return (
    <div className={`application ${dark ? "dark" : "light"}`}>
      <div className="workspace">

        {mobileMenu && (
          <button
            className="mobile-overlay"
            onClick={() => setMobileMenu(false)}
            aria-label="Close navigation"
          />
        )}

        <aside
          className={`sidebar ${mobileMenu ? "sidebar-open" : ""}`}
        >
          <div className="brand">
            <Activity size={27} />
            ARTHORA
          </div>

          <div className="workspace-label">
            <div className="company-icon">
              <Landmark size={20} />
            </div>
            <div>
              <strong>Sharma Enterprises</strong>
              <small>Demo workspace</small>
            </div>
          </div>

          <div className="nav-caption">WORKSPACE</div>

          <nav>
            {navigation.map((item) => (
              <button
                key={item.name}
                className={`nav-item ${
                  page === item.name ? "active" : ""
                }`}
                onClick={() => navigate(item.name)}
              >
                <item.icon size={19} />
                {item.name}
              </button>
            ))}
          </nav>

          <div className="sidebar-bottom">
            <div className="demo-notice">
              <ShieldCheck size={20} />
              <strong>Demo environment</strong>
              <p>
                Explore safely using fictional financial records.
              </p>
            </div>

            <button
              className="nav-item"
              disabled={simulating || loading}
              onClick={() => setEntered(false)}
            >
              <ArrowLeftRight size={18} />
              Back to home
            </button>

            <small>Version 0.1.0</small>
          </div>
        </aside>

        <main className="main-content">

          <header className="topbar">
            <div className="header-actions">
              <button
                className="icon-button mobile-toggle"
                onClick={() => setMobileMenu(!mobileMenu)}
                aria-label="Toggle navigation"
              >
                {mobileMenu ? <X /> : <Menu />}
              </button>

              <span className="breadcrumb">
                Workspace / {page}
              </span>
            </div>

            <div className="header-actions">
              <span className="demo-badge">
                <span className="live-dot" /> Demo mode
              </span>

              <button
                className="icon-button"
                onClick={loadWorkspace}
                disabled={loading || simulating}
                aria-label="Refresh data"
              >
                <RefreshCw size={18} />
              </button>

              <button
                className="icon-button"
                onClick={toggleTheme}
                aria-label="Toggle theme"
              >
                {dark ? <Sun size={19} /> : <Moon size={19} />}
              </button>
            </div>
          </header>

          {loading ? (
            <div className="state-panel">
              <div className="spinner" />
              <h2>Preparing your workspace</h2>
              <p>Loading financial data...</p>
            </div>
          ) : error ? (
            <div className="state-panel">
              <TriangleAlert size={36} />
              <h2>Connection unavailable</h2>
              <p>{error}</p>
              <button
                className="primary-button"
                onClick={loadWorkspace}
              >
                Try again
              </button>
            </div>
          ) : workspace && (
            <div className="page-content">

              {page === "Overview" && (
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">
                        FINANCIAL OVERVIEW
                      </div>
                      <h1>See beyond today.</h1>
                      <p>
                        Your business financial position,
                        at a glance.
                      </p>
                    </div>

                    <span className="date-label">
                      <CalendarDays size={17} />
                      {formatDate(workspace.dashboard.period_end)}
                    </span>
                  </section>

                  <div className="metrics-grid">
                    <MetricCard
                      label="Money available now"
                      value={currency(workspace.dashboard.available_cash)}
                      detail={`${workspace.dashboard.accounts.length} financial accounts`}
                    />
                    <MetricCard
                      label="Money coming in"
                      value={currency(workspace.dashboard.expected_inflow)}
                      detail="Payments expected soon"
                    />
                    <MetricCard
                      label="Planned expenses"
                      value={currency(workspace.dashboard.planned_expenses)}
                      detail="Upcoming expenses"
                    />
                    <MetricCard
                      label="Expected money left"
                      value={currency(workspace.dashboard.projected_balance)}
                      detail="After upcoming payments and expenses"
                      positive={Number(workspace.dashboard.projected_balance) >= 0}
                    />
                  </div>

                  <div className="analytics-grid">
                    <section className="panel">
                      <div className="panel-heading">
                        <div>
                          <h2>Future cash balance</h2>
                          <p>Scheduled future cash movements</p>
                        </div>
                        <ChartNoAxesCombined size={22} />
                      </div>

                      <CashFlowChart
                        forecast={workspace.forecast}
                        dark={dark}
                      />

                      <button
                        className="text-button"
                        onClick={() => navigate("Decision Lab")}
                      >
                        Explore payment delay scenarios
                        <ArrowRight size={16} />
                      </button>
                    </section>

                    <section className="panel">
                      <div className="panel-heading">
                        <div>
                          <h2>Where your money goes</h2>
                          <p>Last 30 days</p>
                        </div>
                      </div>

                      <ExpenseChart
                        categories={workspace.dashboard.expense_categories}
                        dark={dark}
                      />
                    </section>
                  </div>

                  <div className="secondary-grid">
                    <section className="panel">
                      <h2>Cash movement</h2>

                      <div className="cash-row">
                        <ArrowDownLeft className="positive" />
                        <span>Money received</span>
                        <strong className="positive">
                          {currency(workspace.dashboard.total_inflow)}
                        </strong>
                      </div>

                      <div className="cash-row">
                        <ArrowUpRight />
                        <span>Money spent</span>
                        <strong>
                          {currency(workspace.dashboard.total_outflow)}
                        </strong>
                      </div>

                      <div className="cash-row">
                        <span>Net change in cash</span>
                        <strong>
                          {currency(workspace.dashboard.net_cash_flow)}
                        </strong>
                      </div>
                    </section>

                    <section className="panel">
                      <h2>Financial accounts</h2>

                      {workspace.dashboard.accounts.map((account) => (
                        <div className="cash-row" key={account.id}>
                          <Landmark size={19} />
                          <span>{account.name}</span>
                          <strong>{currency(account.balance)}</strong>
                        </div>
                      ))}
                    </section>
                  </div>
                </>
              )}

              {page === "Transactions" && (
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">CASH RECORDS</div>
                      <h1>Transactions</h1>
                      <p>Historical business cash movements.</p>
                    </div>
                  </section>

                  <section className="panel">
                    <div className="panel-heading">
                      <h2>Transaction history</h2>

                      <select
                        value={filter}
                        onChange={(e) => setFilter(e.target.value)}
                      >
                        <option value="all">All transactions</option>
                        <option value="inflow">Inflows</option>
                        <option value="outflow">Outflows</option>
                      </select>
                    </div>

                    <div className="table-wrapper">
                      <table>
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Category</th>
                            <th>Description</th>
                            <th>Type</th>
                            <th>Amount</th>
                          </tr>
                        </thead>

                        <tbody>
                          {workspace.transactions
                            .filter((t) =>
                              filter === "all" ||
                              t.transaction_type === filter
                            )
                            .map((t) => (
                              <tr key={t.id}>
                                <td>{formatDate(t.transaction_date)}</td>
                                <td>{t.category}</td>
                                <td>{t.description || "—"}</td>
                                <td>
                                  <span className={`status ${t.transaction_type}`}>
                                    {t.transaction_type}
                                  </span>
                                </td>
                                <td className={
                                  t.transaction_type === "inflow"
                                    ? "positive"
                                    : ""
                                }>
                                  {t.transaction_type === "inflow" ? "+" : "−"}
                                  {currency(t.amount)}
                                </td>
                              </tr>
                            ))}
                        </tbody>
                      </table>
                    </div>
                  </section>
                </>
              )}

              {page === "Expected Payments" && (
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">INCOMING PAYMENTS</div>
                      <h1>Expected payments</h1>
                      <p>Monitor scheduled incoming funds.</p>
                    </div>
                  </section>

                  <div className="record-grid">
                    {workspace.payments.map((payment) => (
                      <article className="panel" key={payment.id}>
                        <div className="panel-heading">
                          <Wallet size={23} />
                          <span className="status">
                            {payment.status}
                          </span>
                        </div>

                        <h3>{payment.source_name}</h3>
                        <h2 className="record-amount">
                          {currency(payment.amount)}
                        </h2>

                        <div className="cash-row">
                          <span>Source</span>
                          <strong>{payment.source_type}</strong>
                        </div>

                        <div className="cash-row">
                          <span>Due date</span>
                          <strong>{formatDate(payment.due_date)}</strong>
                        </div>

                        <div className="cash-row">
                          <span>Expected date</span>
                          <strong>{formatDate(payment.expected_date)}</strong>
                        </div>

                        <button
                          className="text-button"
                          disabled={
                            payment.status !== "pending" || simulating
                           }
                          
                        onClick={() => {
                          setDelays((current) => ({
                             ...current,
                             [payment.id]: 15,
                          }));

                          setScenario(null);
                          setScenarioError("");
                          navigate("Decision Lab");
                          }}
                        >

                          Simulate delay <ArrowRight size={16} />
                        </button>
                      </article>
                    ))}
                  </div>
                </>
              )}

              {page === "Budgets" && (
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">FINANCIAL PLANNING</div>
                      <h1>Budgets & upcoming expenses</h1>
                      <p>Review upcoming planned expenditure.</p>
                    </div>
                  </section>

                  <div className="metrics-grid">
                    <MetricCard
                      label="Planned spending"
                      value={currency(workspace.dashboard.planned_expenses)}
                      detail="Outstanding scheduled expenses"
                    />
                    <MetricCard
                      label="Money available now"
                      value={currency(workspace.dashboard.available_cash)}
                      detail="Current recorded funds"
                    />
                  </div>

                  <section className="panel">
                    <h2>Upcoming expenses</h2>

                    <div className="table-wrapper">
                      <table>
                        <thead>
                          <tr>
                            <th>Obligation</th>
                            <th>Due date</th>
                            <th>Priority</th>
                            <th>Recurring</th>
                            <th>Amount</th>
                          </tr>
                        </thead>

                        <tbody>
                          {workspace.budgets.map((item) => (
                            <tr key={item.id}>
                              <td>{item.name}</td>
                              <td>{formatDate(item.due_date)}</td>
                              <td>
                                <span className={`status ${item.priority}`}>
                                  {item.priority}
                                </span>
                              </td>
                              <td>{item.is_recurring ? "Yes" : "No"}</td>
                              <td>{currency(item.planned_amount)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>
                </>
              )}

              {page === "Forecast" && (
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">FUTURE CASH PLANNING</div>
                      <h1>Cash flow forecast</h1>
                      <p>See how your available money may change as upcoming payments and expenses occur.</p>
                    </div>
                  </section>

                  <div className="metrics-grid">
                    <MetricCard
                      label="Money available now"
                      value={currency(workspace.forecast.opening_balance)}
                      detail="Current available funds"
                    />
                    <MetricCard
                      label="Lowest expected balance"
                      value={currency(workspace.forecast.minimum_balance)}
                      detail="Lowest projected cash position"
                    />
                    <MetricCard
                      label="Extra money needed"
                      value={currency(workspace.forecast.maximum_funding_gap)}
                      detail="Maximum projected shortfall"
                    />
                    <MetricCard
                      label="Expected money left"
                      value={currency(workspace.forecast.closing_balance)}
                      detail="After all scheduled events"
                    />
                  </div>

                  <IntelligencePanel payments={workspace.payments} />

                  <section className="panel">
                    <h2>Expected money left position</h2>
                    <CashFlowChart
                      forecast={workspace.forecast}
                      dark={dark}
                    />
                  </section>

                  <section className="panel">
                    <h2>Upcoming payments and expenses</h2>
                    <div className="table-wrapper">
                      <table>
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Event</th>
                            <th>Movement</th>
                            <th>Expected money left</th>
                          </tr>
                        </thead>
                        <tbody>
                          {workspace.forecast.timeline.map((event) => (
                            <tr key={event.event_id}>
                              <td>{formatDate(event.date)}</td>
                              <td>{event.name}</td>
                              <td>
                                {event.type === "inflow" ? "+" : "−"}
                                {currency(event.amount)}
                              </td>
                              <td>{currency(event.projected_balance)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>
                </>
              )}

              {page === "Decision Lab" && (
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">BUSINESS DECISION PLANNING</div>
                      <h1>Decision Lab</h1>
                      <p>See whether your business can cover upcoming expenses when payments arrive late.</p>
                    </div>
                  </section>
                  <section className="panel scenario-controls">
                    <h2>What if payments arrive late?</h2>
                    <p className="muted">Adjust each payment independently, then see their combined impact.</p>
                    {workspace.payments.filter(p => p.status === "pending").map(payment => {
                      const days = delays[payment.id] ?? 0;
                      const planned = workspace.forecast.timeline.find(e => e.type === "inflow" && e.event_id === payment.id)?.date ?? payment.expected_date;
                      const revised = new Date(`${planned}T00:00:00Z`);
                      revised.setUTCDate(revised.getUTCDate() + days);
                      return (
                        <article className="delay-payment-card" key={payment.id}>
                          <div className="range-heading"><h3>{payment.source_name}</h3><strong>{currency(payment.amount)}</strong></div>
                          <div className="range-heading muted"><span>Planned arrival: {formatDate(planned)}</span><strong className={days ? "delay-warning" : "positive"}>{days ? `${days} days late` : "On time"}</strong></div>
                          <label htmlFor={`delay-${payment.id}`}>Payment delay</label>
                          <input id={`delay-${payment.id}`} type="range" min={0} max={90} step={1} value={days} disabled={simulating} onChange={e => {
                            const value = Number(e.target.value);
                            setDelays(current => ({ ...current, [payment.id]: value }));
                            setScenario(null);
                            setScenarioError("");
                          }} />
                          <div className="range-heading muted"><span>On time</span><span>90 days late</span></div>
                          <div className="revised-date">New arrival date: <strong>{formatDate(revised.toISOString().slice(0, 10))}</strong></div>
                        </article>
                      );
                    })}
                    <div className="scenario-actions">
                      <button className="primary-button" onClick={runSimulation} disabled={simulating || !workspace.payments.some(p => p.status === "pending")}><FlaskConical size={18}/>{simulating ? "Calculating impact..." : "See business impact"}</button>
                      <button className="text-button" disabled={simulating} onClick={() => { setDelays({}); setScenario(null); setScenarioError(""); }}><RefreshCw size={16}/>Reset all delays</button>
                    </div>
                    {scenarioError && <p className="negative" role="alert">{scenarioError}</p>}
                  </section>
                  {scenario && (
                    <>
                      <section className={`panel impact-summary ${scenario.has_shortage ? "impact-danger" : "impact-safe"}`} aria-live="polite">
                        <h2>What this means for your business</h2>
                        {scenario.has_shortage ? <>
                          <h3 className="negative">Your business may run short of money.</h3>
                          <p>You may need up to <strong>{currency(scenario.scenario.maximum_funding_gap)}</strong> in extra funds to cover scheduled expenses.</p>
                          {scenario.scenario.first_shortage_date && <p>First shortage: <strong>{formatDate(scenario.scenario.first_shortage_date)}</strong>.</p>}
                        </> : <>
                          <h3 className="positive">Your scheduled expenses remain covered.</h3>
                          <p>Your lowest expected balance is {currency(scenario.scenario.minimum_balance)}.</p>
                          {Number(scenario.minimum_balance_reduction) > 0 ? <p>However, your minimum available cash falls by <strong className="delay-warning">{currency(scenario.minimum_balance_reduction)}</strong>, leaving less room for unexpected expenses.</p> : <p>The lowest balance is unchanged from your original plan.</p>}
                        </>}
                      </section>
                      <div className="metrics-grid">
                        <MetricCard label="Extra money needed" value={currency(scenario.scenario.maximum_funding_gap)} detail="Maximum extra funds required" positive={!scenario.has_shortage}/>
                        <MetricCard label="Lowest expected balance" value={currency(scenario.scenario.minimum_balance)} detail={`Original plan: ${currency(scenario.baseline.minimum_balance)}`}/>
                        <MetricCard label="Expenses at risk" value={String(scenario.scenario.affected_obligations.length)} detail="Expenses that may not be fully covered"/>
                        <MetricCard label="Money arriving late" value={currency(scenario.total_delayed_amount)} detail={`${scenario.delayed_payments.length} delayed payments`}/>
                      </div>
                      <section className="panel"><h2>Original plan vs. delayed payments</h2><CashFlowChart forecast={scenario.scenario} baseline={scenario.baseline} dark={dark}/></section>
                      {scenario.delayed_payments.length > 0 && <section className="panel"><h2>Changes to incoming payments</h2><div className="table-wrapper"><table><thead><tr><th>Payment</th><th>Amount</th><th>Original date</th><th>New date</th><th>Delay</th></tr></thead><tbody>{scenario.delayed_payments.map(p => <tr key={p.payment_id}><td>{p.name}</td><td>{currency(p.amount)}</td><td>{formatDate(p.original_date)}</td><td>{formatDate(p.revised_date)}</td><td>{p.delay_days} days</td></tr>)}</tbody></table></div></section>}
                      <section className="panel">
                        <h2>Expenses that may be affected</h2>
                        {scenario.scenario.affected_obligations.length === 0 ? <p className="positive">No scheduled expenses are identified as short of funds.</p> : scenario.scenario.affected_obligations.map(item => <div className="affected-expense" key={item.event_id}><div className="range-heading"><strong>{item.name}</strong><strong className="negative">{currency(item.unfunded_amount)} short</strong></div><p className="muted">Due: {formatDate(item.date)} · Priority: {item.priority}</p><p>Of the {currency(item.amount)} needed, {currency(item.unfunded_amount)} may not be covered on its scheduled date.</p></div>)}
                      </section>
                      <section className="panel"><h2>What you could do next</h2><div className="action-suggestions">{scenario.has_shortage ? <><p>Follow up with customers about earlier or partial payments.</p><p>Review flexible expenses and protect essential payments such as salaries and rent.</p><p>Check available funds before committing to further spending.</p></> : <p>Keep money available for unexpected expenses and monitor upcoming payments.</p>}</div><p className="disclaimer">General planning suggestions only. No alternative plan has been calculated or applied automatically.</p></section>
                    </>
                  )}
                  <p className="disclaimer">Hypothetical simulation using fictional data. Actual records remain unchanged. All delayed payments are assumed to eventually arrive, and same-day receipts precede expenses. Delays are selected manually, not predicted by machine learning.</p>
                </>
              )}

              <footer className="dashboard-footer">
                ARTHORA · Financial Intelligence · Demo v0.1.0
              </footer>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
