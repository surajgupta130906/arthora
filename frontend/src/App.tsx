import Reports from "./components/Reports";
import { ProgressButton, Skeleton, ThemeToggle } from "./components/MotionControls";
import { useLandingMotion } from "./lib/landingMotion";
import Preview from "./components/Preview";
import WorkspaceSearch from "./components/WorkspaceSearch";
import RiskReviewPanel from "./components/RiskReviewPanel";
import Insights from "./components/Insights";
import { Overview, WorkspaceHeading } from "./components/Overview";
import { useSectionNavigation } from "./components/useSectionNavigation";
import BudgetReview from "./components/BudgetReview";
import { BillLocks, ExtensionLimit, PaymentPlan } from "./components/PaymentPlan";
import RecordList from "./components/RecordList";
import { useEffect, useState } from "react";

import {
  ArrowRight,
  ChartNoAxesCombined,
  FlaskConical,
  TriangleAlert,
  RefreshCw,
  Layers3,
} from "lucide-react";

import { financeApi } from "./services/api";
import { currency, formatDate } from "./lib/format";

import { AppShell } from "./components/AppShell";
import { workspaceNavigation, type WorkspacePage } from "./components/workspaceNavigation";
import MetricCard from "./components/MetricCard";
import WorkspaceApp from "./components/WorkspaceApp";
import IntelligencePanel from "./components/IntelligencePanel";
import CashFlowChart from "./components/charts/CashFlowChart";

import type {
  Dashboard,
  Transaction,
  ExpectedPayment,
  BudgetItem,
  Forecast,
  MultipleDelayScenario,
} from "./types/finance";

import "./App.css";
import "./components/WorkspaceDesign.css";
import "./components/MotionControls.css";

function Feature({ children }: {children: React.ReactNode}) {
  const tilt = useLandingMotion("tilt");
  return <article className="tilt-frame" {...tilt}><div className="feature-card">{children}</div></article>;
}

type Page =
  | "Overview"
  | "Transactions"
  | "Expected Payments"
  | "Budgets"
  | "Forecast"
  | "Decision Lab"
  | "Cash accounts"
  | "Insights"
  | "Reports"
  | "Profile";

const demoPages: Record<WorkspacePage, Page> = {
  Overview: "Overview",
  accounts: "Cash accounts",
  transactions: "Transactions",
  "expected-payments": "Expected Payments",
  budgets: "Budgets",
  Forecast: "Forecast",
  "Decision Lab": "Decision Lab",
  Insights: "Insights",
  Reports: "Reports",
  Profile: "Profile",
};
const navigation = workspaceNavigation.map(item => ({
  id: demoPages[item.id], label: item.label, icon: item.icon,
}));

interface Workspace {
  dashboard: Dashboard;
  transactions: Transaction[];
  payments: ExpectedPayment[];
  budgets: BudgetItem[];
  forecast: Forecast;
}

export default function App({ initialWorkspace = false }: { initialWorkspace?: boolean }) {
  const [workspaceMode, setWorkspaceMode] = useState(initialWorkspace);
  const [entered, setEntered] = useState(false);
  const [dark, setDark] = useState(
    () => localStorage.getItem("theme") !== "light"
  );

  const { page, navigate, presets, renderSection, resetSections, insightView, switchInsight, openInsight, back, previous, review } = useSectionNavigation<Page>("Overview");

  const [workspace, setWorkspace] =
    useState<Workspace | null>(null);

  const [demoRevision, setDemoRevision] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [delays, setDelays] =
  useState<Record<number, number>>({});

  const [scenario, setScenario] =
  useState<MultipleDelayScenario | null>(null);
  const [locks, setLocks] = useState<number[]>([]);
  const [extension, setExtension] = useState(7);
  const [simulating, setSimulating] = useState(false);
  const [scenarioError, setScenarioError] = useState("");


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

      setDemoRevision(n => n + 1);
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
      adjustments, extension, locks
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
  const magnet = useLandingMotion("magnet");
  function toggleTheme() {
    setDark((current) => !current);
  }

  if (workspaceMode) {
    return <div className={`application ${dark ? "dark" : "light"}`}>
      <WorkspaceApp onBack={() => setWorkspaceMode(false)} dark={dark} onToggleTheme={toggleTheme} />
    </div>;
  }

  if (!entered) {
    return (
      <div className={`application ${dark ? "dark" : "light"}`}>
        <div className="landing">

          <header className="landing-nav">
            <div className="brand">
              <img src="/arthora.svg" alt=""/>
              ARTHORA
            </div>

            <div className="header-actions">
              <ThemeToggle dark={dark} toggle={toggleTheme}/>

              <button
                className="primary-button"
                onClick={enterDemo}
              >
                Explore demo <ArrowRight size={16} />
              </button>
            </div>
          </header>

          <section className="hero">
            <div className="hero-copy">
              <div className="eyebrow"><span className="live-dot"/> Cash flow for small businesses</div>
              <h1>See beyond<br/><span>the balance.</span></h1>
              <p>Track payments, plan for upcoming bills and see how a late invoice could affect your cash.</p>
              <div className="hero-actions">
                <button className="magnetic-action" {...magnet} onClick={() => setWorkspaceMode(true)}>
                  <span className="primary-button">Open business workspace <ArrowRight size={17}/></span>
                </button>
                <button className="ws-secondary" onClick={enterDemo}>Launch interactive demo</button>
              </div>
              <small className="muted">Explore the demo with fictional data. No sign-up needed.</small>
            </div>
            <Preview/>
          </section>

          <section className="feature-grid">
            {[
              {
                icon: ChartNoAxesCombined,
                title: "See what’s due",
                description:
                  "Follow incoming payments, bills and your projected balance on one timeline.",
              },
              {
                icon: FlaskConical,
                title: "Test late payments",
                description:
                  "Check which bills could fall short if several customers pay late together.",
              },
              {
                icon: Layers3,
                title: "Plan collections",
                description:
                  "Compare how much to collect from each customer and when to ask.",
              },
            ].map((feature) => (
              <Feature key={feature.title}>
                <feature.icon size={27} />
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </Feature>
            ))}
          </section>

          <footer className="landing-footer">
            <span>ARTHORA · Financial Intelligence</span>
            <span>Cash flow and working capital</span>
          </footer>
        </div>
      </div>
    );
  }

  return (
    <div className={`application ${dark ? "dark" : "light"}`}>
      <AppShell links={navigation}
        finder={workspace && <WorkspaceSearch revision={demoRevision} go={(target, query) => navigate(demoPages[target], query)}
          insight={view => openInsight("Insights", view)} demo={{
            accounts: workspace.dashboard.accounts.map(a => ({ ...a })),
            transactions: workspace.transactions.map(t => ({ ...t, account_name: workspace.dashboard.accounts.find(a => a.id === t.account_id)?.name ?? null })),
            "expected-payments": workspace.payments.map(p => ({ ...p })),
            budgets: workspace.budgets.map(b => ({ ...b })),
          }}/>}
        active={page} onNavigate={navigate} back={back} previous={previous} workspaceName="Sharma Enterprises"
        workspaceDetail="Demo workspace" demo dark={dark} onToggleTheme={toggleTheme}
        onHome={() => { resetSections(); setEntered(false); }} onProfile={() => navigate("Profile")} profileName="Demo profile"
        onRefresh={loadWorkspace} refreshing={loading || simulating}>
          {loading && !workspace ? (
            <div className="page-content"><Skeleton kind="overview" label="Preparing your workspace…"/></div>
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

              {renderSection("Overview", <>
                <WorkspaceHeading date={workspace.dashboard.period_end} risk={() => openInsight("Insights", "Payment risk")}/>
                <Overview dashboard={workspace.dashboard} forecast={workspace.forecast} demo dark={dark}
                  go={(target, query) => navigate(demoPages[target], query)}/>
              </>)}

              {renderSection("Transactions",
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">CASH RECORDS</div>
                      <h1>Transactions</h1>
                      <p>Historical business cash movements.</p>
                    </div>
                  </section>

                  <RecordList kind="transactions" preset={presets.Transactions} records={workspace.transactions.map(t => ({
                    ...t, account_name: workspace.dashboard.accounts.find(a => a.id === t.account_id)?.name ?? null,
                  }))}/>
                </>
              )}

              {renderSection("Expected Payments",
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">INCOMING PAYMENTS</div>
                      <h1>Customer payments</h1>
                      <p>Monitor scheduled incoming funds.</p>
                    </div>
                  </section>

                  <RecordList kind="expected-payments" preset={presets["Expected Payments"]} records={workspace.payments.map(p => ({ ...p }))}
                    actions={payment => payment.status === "pending" && <button className="ws-link" disabled={simulating}
                      onClick={() => {
                        setDelays(current => ({ ...current, [Number(payment.id)]: 15 }));
                        setScenario(null);
                        setScenarioError("");
                        navigate("Decision Lab");
                      }}>Simulate delay <ArrowRight size={16}/></button>}/>
                </>
              )}

              {renderSection("Budgets",
                <>
                  <section className="page-heading">
                    <div>
                      <div className="eyebrow">FINANCIAL PLANNING</div>
                      <h1>Budgets & bills</h1>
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

                  <BudgetReview/>
                  <RecordList kind="budgets" preset={presets.Budgets} records={workspace.budgets.map(b => ({ ...b }))}/>
                </>
              )}

              {renderSection("Forecast",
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

              {review && <RiskReviewPanel review={review} dark={dark} manual={() => navigate("Decision Lab")}
                revision={demoRevision}/>}
              {renderSection("Decision Lab",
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
                    <BillLocks bills={workspace.budgets} locks={locks} disabled={simulating || !extension}
                      onChange={ids => { setLocks(ids); setScenario(null); }}/>
                    <ExtensionLimit value={extension} disabled={simulating} onChange={days => { setExtension(days); setScenario(null); }}/>
                    <div className="scenario-actions">
                      <ProgressButton className="primary-button" onClick={runSimulation} busy={simulating} pending="Calculating…" disabled={!workspace.payments.some(p => p.status === "pending")}><FlaskConical size={18}/>See business impact</ProgressButton>
                      <button className="text-button" disabled={simulating} onClick={() => { setExtension(7); setLocks([]); setDelays({}); setScenario(null); setScenarioError(""); }}><RefreshCw size={16}/>Reset all delays</button>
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
                      <PaymentPlan result={scenario}/>
                    </>
                  )}
                  <p className="disclaimer">Hypothetical simulation using fictional data. Actual records remain unchanged. All delayed payments are assumed to eventually arrive, and same-day receipts precede expenses. These manual delays are separate from the estimates in Payment risk.</p>
                </>
              )}

              {renderSection("Cash accounts", <>
                <section className="page-heading"><div><div className="eyebrow">CASH MANAGEMENT</div>
                  <h1>Cash accounts</h1><p>Balances in your fictional business accounts.</p></div></section>
                <RecordList kind="accounts" preset={presets["Cash accounts"]} records={workspace.dashboard.accounts.map(a => ({ ...a, account_type: a.type }))}/>
              </>)}
              {renderSection("Insights", <>
                <section className="page-heading"><div><div className="eyebrow">FINANCIAL INTELLIGENCE</div>
                  <h1>Business insights</h1><p>Explore spending patterns and payment risk.</p></div></section>
                <Insights view={insightView} setView={switchInsight}
                  reviewPayment={item => navigate("Decision Lab", undefined, item)} revision={demoRevision} dark={dark} onNavigate={(target, query) => navigate(demoPages[target], query)} />
              </>)}
              {renderSection("Reports", <>
                <section className="page-heading"><h1>Reports</h1></section>
                <Reports name="Sharma Enterprises · Demo" revision={demoRevision} go={(target,query)=>navigate(demoPages[target],query)}/>
              </>)}
              {renderSection("Profile", <>
                <section className="page-heading"><div><div className="eyebrow">WORKSPACE SETTINGS</div>
                  <h1>Demo profile</h1><p>This workspace uses fictional business data.</p></div></section>
                <section className="panel ws-card"><h2>Sharma Enterprises</h2>
                  <p className="muted">Explore a personal business workspace to manage your own records.</p>
                  <button className="primary-button" onClick={() => { resetSections(); setEntered(false); setWorkspaceMode(true); }}>
                    Open business workspace <ArrowRight size={16}/>
                  </button>
                </section>
              </>)}

              <footer className="dashboard-footer">
                ARTHORA · Financial Intelligence · Demo v0.1.0
              </footer>
            </div>
          )}
      </AppShell>
    </div>
  );
}
