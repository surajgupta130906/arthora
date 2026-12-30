import Reports from "./Reports";
import { ProgressButton, Skeleton } from "./MotionControls";
import WorkspaceSearch from "./WorkspaceSearch";
import RiskReviewPanel from "./RiskReviewPanel";
import TransactionMatch from "./TransactionMatch";
import { Activity as AuditTrail, Alerts, OperationForm, type Operation } from "./Operations";
import { BillCheck } from "./DelayPlanner";
import type { BudgetDraft } from "../lib/delayBudget";
import Insights from "./Insights";
import { type Query } from "../lib/recordQuery";
import { useSectionNavigation } from "./useSectionNavigation";
import BalanceAdjustment from "./BalanceAdjustment";
import type { AdjustmentMode } from "../lib/balanceAdjustment";
import CategoryField from "./CategoryField";
import BudgetReview from "./BudgetReview";
import { ExtensionLimit, BillLocks, PaymentPlan } from "./PaymentPlan";
import RecordList from "./RecordList";
import { useCallback, useEffect, useImperativeHandle, type Ref, useRef, useState, type FormEvent } from "react";
import { flushSync } from "react-dom";
import axios from "axios";
import {
  ArrowRight,
  ChartNoAxesCombined, CircleHelp, FlaskConical,
  LogOut, Target,
} from "lucide-react";
import { workspaceClient, type WorkspaceIdentity, type FinancialRecord, type RecordKind } from "../services/workspaceApi";
import { currency, formatDate } from "../lib/format";
import type { Dashboard, Forecast, MultipleDelayScenario, PaymentDelay } from "../types/finance";
import { AppShell } from "./AppShell";
import { workspaceNavigation, type WorkspacePage } from "./workspaceNavigation";
import MetricCard from "./MetricCard";
import CashFlowChart from "./charts/CashFlowChart";
import { Overview, WorkspaceHeading, CashSchedule } from "./Overview";
import "./WorkspaceApp.css";

type Page = WorkspacePage;
type Proposal = { draft: BudgetDraft; saved: () => void };
type BudgetEditor = { propose: (proposal:Proposal) => void };
const navigation = workspaceNavigation;
const kinds: RecordKind[] = ["accounts", "transactions", "expected-payments", "budgets"];
function today() {
  return new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Kolkata" });
}
function errorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d: { loc?: (string | number)[]; msg?: string }) =>
      `${d.loc?.slice(1).join(".") || "Form"}: ${d.msg?.replace(/^Value error, /, "") || "Invalid value"}`).join(" · ");
    if (!error.response) return "Cannot reach the backend. Check that FastAPI is running.";
  }
  return "The request could not be completed. Please try again.";
}
function label(page: Page) { return navigation.find(n => n.id === page)?.label ?? page; }

export default function WorkspaceApp({ onBack, dark, onToggleTheme }: {
  onBack: () => void; dark: boolean; onToggleTheme: () => void;
}) {
  const [token, setToken] = useState(() => sessionStorage.getItem("arthora-session") ?? "");
  const [identity, setIdentity] = useState<WorkspaceIdentity | null>(null);
  const [register, setRegister] = useState(false);
  const [orgId, setOrgId] = useState<number | null>(null);
  const { page, navigate, presets, renderSection, resetSections, insightView, switchInsight, openInsight, back, previous, review } = useSectionNavigation<Page>("Overview");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const budgetEditor = useRef<BudgetEditor>(null);
  const [revision, setRevision] = useState(0);
  const updates = useRef<BroadcastChannel | null>(null);
  useEffect(() => {
    if (!token) return;
    let active = true;
    workspaceClient(token).get<WorkspaceIdentity>("/auth/me").then(({ data }) => {
      if (active) { setIdentity(data); setOrgId(current => current ?? data.workspaces[0]?.id ?? null); }
    }).catch(() => {
      if (active) {
        sessionStorage.removeItem("arthora-session"); setToken(""); setIdentity(null); setOrgId(null);
        setError("Please sign in again to verify your session.");
      }
    });
    return () => { active = false; };
  }, [token]);
  useEffect(() => {
    if (!token || !orgId || typeof BroadcastChannel === "undefined") return;
    const channel = new BroadcastChannel("arthora-ledger");
    updates.current = channel;
    channel.onmessage = event => {
      if (event.data === orgId) setRevision(n => n + 1);
    };
    return () => { channel.close(); updates.current = null; };
  }, [token, orgId]);

  const refreshWorkspace = useCallback(() => {
    setRevision(n => n + 1);
    // Share only an invalidation signal. Every tab reloads via its own session.
    updates.current?.postMessage(orgId);
  }, [orgId]);

  async function authenticate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setBusy(true); setError("");
    try {
      const { data } = await workspaceClient("").post<{ access_token: string }>(
        `/auth/${register ? "register" : "login"}`, Object.fromEntries(new FormData(e.currentTarget)));
      sessionStorage.setItem("arthora-session", data.access_token); setToken(data.access_token);
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  }
  async function logout() {
    try { await workspaceClient(token).post("/auth/logout"); }
    catch { setError("Local session cleared. Server sign-out could not be confirmed."); }
    finally {
      sessionStorage.removeItem("arthora-session"); setToken(""); setIdentity(null);
      setOrgId(null); resetSections();
    }
  }
  if (!identity || !orgId) return <main className="ws-auth">
    <section className="ws-auth-card">
      <div className="ws-mark"><img src="/arthora.svg" alt=""/> ARTHORA</div>
      <h1>{token ? "Opening workspace" : register ? "Create your business workspace" : "Sign in to your workspace"}</h1>
      <p>Manage cash, upcoming payments and business decisions in one place.</p>
      {error && <div className="ws-alert" role="alert">{error}</div>}
      {!token && <>
        <form className="ws-form" onSubmit={authenticate}>
          <label>Email address<input name="email" type="email" autoComplete="email" required /></label>
          <label>Password<input name="password" type="password" minLength={12} maxLength={128}
            autoComplete={register ? "new-password" : "current-password"} required /></label>
          {register && <>
            <label>Full name<input name="full_name" maxLength={100} required /></label>
            <label>Business name<input name="organization_name" maxLength={150} required /></label>
          </>}
          <ProgressButton busy={busy} pending={register ? "Creating…" : "Signing in…"}>{register ? "Create workspace" : "Sign in"} <ArrowRight size={16}/></ProgressButton>
        </form>
        <button className="ws-link" onClick={() => { setRegister(!register); setError(""); }}>
          {register ? "Already registered? Sign in" : "New business? Create an account"}
        </button>
      </>}
      <button className="ws-link" onClick={onBack}>← Back to Arthora home</button>
    </section>
  </main>;

  const org = identity.workspaces.find(w => w.id === orgId);
  const alerts = <Alerts userId={identity.id} token={token} orgId={orgId} writable={org?.role !== "viewer"} revision={revision}
          navigate={navigate} refresh={refreshWorkspace}/>;
  return <AppShell links={navigation.map(n => ({ id: n.id, label: n.label, icon: n.icon }))}
    finder={<WorkspaceSearch token={token} orgId={orgId} revision={revision} go={navigate} insight={view => openInsight("Insights", view)}/>}
    active={page} onNavigate={navigate} back={back} previous={previous} workspaceName={org?.name ?? "Business"}
    workspaceDetail={org?.role ?? "Business workspace"} dark={dark} onToggleTheme={onToggleTheme}
    onHome={onBack} onProfile={() => navigate("Profile")} profileName={identity.full_name}>
      <div className="page-content" key={orgId}>
        <WorkspaceHeading date={today()} title={page === "Overview" ? undefined : label(page)}
          risk={() => openInsight("Insights", "Payment risk")}>{alerts}</WorkspaceHeading>
        {error && <div className="ws-alert" role="alert">{error}</div>}
        {kinds.map(kind => renderSection(kind,
          <Records editor={kind === "budgets" ? budgetEditor : undefined}
            canAdjust={org?.role !== "viewer"} preset={presets[kind]} token={token} orgId={orgId} kind={kind}
            revision={revision} onChange={refreshWorkspace} onNavigate={navigate} />))}
        {renderSection("Overview", <Summary token={token} orgId={orgId} revision={revision} onNavigate={navigate} dark={dark} />)}
        {renderSection("Forecast", <Summary token={token} orgId={orgId} revision={revision} onNavigate={navigate} dark={dark} forecast />)}
        {review && <RiskReviewPanel review={review} dark={dark} manual={() => navigate("Decision Lab")}
          revision={revision} orgId={orgId} token={token}/>}
        {renderSection("Decision Lab", <Decision writable={org?.role !== "viewer"} token={token} orgId={orgId} revision={revision} onNavigate={navigate} dark={dark} />)}
        {renderSection("Insights", <Insights view={insightView} setView={switchInsight}
          createBudget={(draft, saved) => {
            // Mount the existing lazy editor before handing it the proposal.
            flushSync(() => navigate("budgets"));
            budgetEditor.current?.propose({ draft, saved });
          }}
          reviewPayment={item => navigate("Decision Lab", undefined, item)} writable={org?.role !== "viewer"} dark={dark} onNavigate={navigate} token={token} orgId={orgId} revision={revision} />)}
        {renderSection("Reports", <Reports token={token} orgId={orgId} revision={revision} go={navigate}
          writable={org?.role !== "viewer"} refresh={refreshWorkspace} name={org?.name ?? "Workspace"}/>)}
        {renderSection("Profile", <section className="panel ws-card ws-form">
          <h2>Account details</h2><p>{identity.full_name}</p><p>{identity.email}</p>
          <label>Business workspace<select value={orgId} onChange={e => { resetSections(); setOrgId(Number(e.target.value)); }}>
            {identity.workspaces.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
          </select></label>
          <button className="ws-secondary" onClick={logout}><LogOut size={16}/> Sign out</button>
        </section>)}
      </div>
  </AppShell>;
}

function Balances({ accounts }: { accounts: { id: number; name: string; balance: number | string }[] }) {
  if (!accounts.length) return null;
  return <section className="cash-breakdown" aria-label="Current account balances">
    {accounts.map(a => <div key={a.id}>
      <span>{a.name}</span>
      <strong className={Number(a.balance) < 0 ? "negative" : ""}>{currency(a.balance)}</strong>
    </div>)}
  </section>;
}

type Account = FinancialRecord & { id: number; name: string; balance: number | string };

function Records({ editor, canAdjust, preset, token, orgId, kind, revision, onChange, onNavigate }: {
  editor?: Ref<BudgetEditor>;
  canAdjust: boolean; preset?: Query; token: string; orgId: number; kind: RecordKind; revision: number;
  onChange: () => void; onNavigate: (page: Page) => void;
}) {
  const [operation, setOperation] = useState<Operation>();
  function manage(kind: Operation["kind"], row: FinancialRecord) {
    setOperation({kind, row}); setShowForm(false); setEditing(null);
    setError(""); setNotice(""); window.scrollTo(0,0);
  }
  const [records, setRecords] = useState<FinancialRecord[]>([]);
  const [adjusting, setAdjusting] = useState<FinancialRecord | null>(null);
  const [editing, setEditing] = useState<FinancialRecord | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [direction, setDirection] = useState(String(editing?.transaction_type ?? "inflow"));
  const [paymentStatus, setPaymentStatus] = useState("pending");
  const [postingKey, setPostingKey] = useState("");
  const [recurring, setRecurring] = useState(false);
  const [partial, setPartial] = useState(false);
  const [total, setTotal] = useState("");
  const [plan, setPlan] = useState<Omit<BudgetDraft, "cost" | "timing"> & { timing?: BudgetDraft["timing"] }>({ due: today(), months: 3, reserve: "" });
  const isBill = kind === "budgets";
  const isReceipt = kind === "expected-payments";
  const finalStatus = isBill ? "paid" : "received";
  const prior = Number(editing?.settled_amount ?? 0);
  const previousHistory = editing?.status === finalStatus && prior === 0;
  const posting = (isBill || isReceipt) && paymentStatus === finalStatus && !previousHistory;
  const remaining = prior > 0 ? Number(editing?.remaining_amount) : Number(total);
  const monthsEnabled = isBill && !editing && recurring && paymentStatus === "planned";
  const [selectedCategory, setSelectedCategory] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    const api = workspaceClient(token);
    const path = `/workspaces/${orgId}`;
    const accountRequest = api.get<Account[]>(`${path}/accounts`);
    const listRequest = kind === "accounts" ? accountRequest : api.get<FinancialRecord[]>(`${path}/${kind}`);
    Promise.all([accountRequest, listRequest]).then(([cash, list]) => {
      if (!active) return;
      setAccounts(cash.data);
      setRecords(list.data);
      setLoading(false);
    }).catch(e => {
      if (active) { setError(errorMessage(e)); setLoading(false); }
    });
    return () => { active = false; };
  }, [token, orgId, kind, revision]);
  const [queued, queue] = useState<Proposal>();
  const afterSave = useRef<Proposal["saved"]>(undefined);
  function open(record: FinancialRecord | null, settle = false, incoming?: Proposal) {
    const proposal = incoming?.draft;
    afterSave.current = incoming?.saved;
    if (incoming) queue(undefined);
    setPlan(proposal ? { ...proposal, months:proposal.months > 1 ? proposal.months : 3 }
      : {due:String(record?.due_date ?? today()), months:3, reserve:""});
    setAdjusting(null); setOperation(undefined);
    setEditing(record); setDirection(String(record?.transaction_type ?? "inflow"));
    setPaymentStatus(settle ? finalStatus : String(record?.status ?? (isBill ? "planned" : "pending")));
    setPostingKey(crypto.randomUUID());
    setRecurring(proposal ? proposal.months > 1 : record?.is_recurring === true);
    setPartial(false);
    setTotal(String(proposal?.cost ?? record?.planned_amount ?? record?.amount ?? ""));
    window.scrollTo(0, 0);
    setSelectedCategory(String(record?.category ?? ""));
    setError(""); setNotice(""); setShowForm(true);
  }
  useImperativeHandle(editor, () => ({
    propose(incoming) {
      window.scrollTo(0, 0);
      if (showForm || operation || busy) queue(incoming);
      else open(null, false, incoming);
    },
  }));

  function openAdjustment(account: FinancialRecord) {
    setShowForm(false); setEditing(null); setAdjusting(account);
    setPostingKey(crypto.randomUUID()); setError(""); setNotice("");
    window.scrollTo(0, 0);
  }

  async function adjustBalance(mode: AdjustmentMode, amount: string, reason: string) {
    if (!adjusting || busy) return;
    setBusy(true); setError("");
    try {
      const { data } = await workspaceClient(token).post(
        `/workspaces/${orgId}/accounts/${adjusting.id}/adjustments`,
        { key: postingKey, mode, amount, reason, expected_balance: adjusting.balance_exact });
      setAdjusting(null);
      setNotice(`${adjusting.name} balance updated to ${currency(data.balance)}. Correction saved in Transactions.`);
      onChange();
    } catch (err) {
      setError(errorMessage(err));
      if (axios.isAxiosError(err) && err.response?.status === 409) {
        setAdjusting(null); onChange();
      }
    } finally { setBusy(false); }
  }

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault(); setError(""); setBusy(true);
    const raw = Object.fromEntries(new FormData(e.currentTarget));
    const data: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(raw)) data[key] = typeof value === "string" ? value : "";
    for (const key of ["issued_date", "received_date", "description", "notes"]) {
      if (data[key] === "") data[key] = null;
    }
    if (kind === "transactions") data.account_id = Number(data.account_id);
    if (prior && editing) {
      const fields = isBill ? ["name", "category", "planned_amount", "due_date", "priority", "is_recurring"] :
        ["source_name", "source_type", "amount", "issued_date", "due_date", "expected_date", "notes"];
      for (const field of fields) data[field] = editing[field];
      data.status = finalStatus;
    }
    if (isReceipt && paymentStatus !== "received") data.received_date = null;
    if (posting) {
      const datePaid = data.date_paid;
      if (isReceipt) data.received_date = datePaid;
      data.posting = {
        key: postingKey, account_id: Number(data.cash_account), date_paid: datePaid,
        amount: partial ? data.instalment : String(remaining), prior_settled: prior,
      };
      delete data.date_paid;
      delete data.cash_account;
      delete data.instalment;
    }
    try {
      const api = workspaceClient(token);
      const path = `/workspaces/${orgId}/${kind}`;
      const saved = editing ? await api.put(`${path}/${editing.id}`, data) : await api.post(path, data);
      const balance = Number(saved.data.remaining_amount);
      afterSave.current?.();
      afterSave.current = undefined;
      setShowForm(false); setEditing(null);
      setNotice(posting ? `Transaction recorded. ${balance ? currency(balance) + " outstanding." : "Fully settled."}`
        : Number(data.months) > 1 ? `${data.months} monthly bills scheduled.` : "Record saved.");
      onChange();
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  }
  async function remove(record: FinancialRecord) {
    const historical = isBill && record.status === "paid" && !Number(record.settled_amount);
    const message = historical
      ? "This bill has no linked payment. Deleting it will leave separately entered expenses and chart totals unchanged. Delete only the bill?"
      : "Delete this record?";
    if (!window.confirm(message)) return;
    setError(""); setBusy(true);
    try {
      await workspaceClient(token).delete(`/workspaces/${orgId}/${kind}/${record.id}`);
      setNotice("Record deleted."); onChange();
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  }
  async function voidBill(record: FinancialRecord) {
    const amount = currency(String(record.settled_amount));
    const outstanding = Number(record.remaining_amount);
    const message = [
      `Void “${record.name}” and reverse all ${amount} of linked expenses?`,
      outstanding > 0 ? `The unpaid ${currency(outstanding)} will also be cancelled.` : "",
      "This corrects the books only. It does not issue a bank refund. The original entries will remain on file. This cannot be undone.",
    ].filter(Boolean).join("\n\n");
    if (!window.confirm(message)) return;
    window.scrollTo(0, 0);
    setBusy(true); setError(""); setNotice("");
    try {
      await workspaceClient(token).post(`/workspaces/${orgId}/budgets/${record.id}/void`, {
        confirmed_amount: record.settled_amount,
      });
      setShowForm(false); setEditing(null);
      setNotice(`Bill voided. ${amount} in linked expenses reversed.`);
      onChange();
    } catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  }
  async function importCsv(file: File) {
    if (file.size > 1_000_000) { setError("CSV must be under 1 MB."); return; }
    setBusy(true); setError(""); setNotice("");
    try {
      const { data } = await workspaceClient(token).post<{ imported: number }>(
        `/workspaces/${orgId}/transactions/import`, { csv_text: await file.text() });
      setNotice(`Imported ${data.imported} transactions.`); onChange();
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  }
  const value = (key: string, fallback = "") => String(editing?.[key] ?? fallback);
  const latestAccount = adjusting && accounts.find(a => a.id === adjusting.id);
  const activeAccounts = accounts.filter(a => a.is_active !== false);
  const title = { accounts: "cash account", transactions: "transaction", "expected-payments": "customer payment", budgets: "budget or bill" }[kind];
  return <>
    <div className="ws-actions">
      <button className="ws-primary" disabled={busy} onClick={() => open(null)}>+ Add {title}</button>
      {kind === "transactions" && <label className="ws-secondary ws-upload">Import CSV
        <input type="file" accept=".csv,text/csv" disabled={busy} onChange={e => {
          const f = e.target.files?.[0]; if (f) void importCsv(f); e.target.value = "";
        }} /></label>}
    </div>
    {queued && <div className="ws-notice">Proposal for {currency(queued.draft.cost)} · {formatDate(queued.draft.due)}.
      {showForm || operation ? " Finish or cancel the current form first." :
        <button className="ws-link" disabled={busy} onClick={() => open(null, false, queued)}>Use proposal</button>}
      <button className="ws-link" onClick={() => queue(undefined)}>Discard proposal</button></div>}
    {error && <div className="ws-alert" role="alert">{error}</div>}
    {notice && <div className="ws-notice" role="status">{notice}</div>}
    {kind === "transactions" && <>
      <AuditTrail token={token} orgId={orgId} revision={revision}/>
      <Balances accounts={accounts}/>
    </>}
    {operation?.kind === "match" ? <TransactionMatch key={String(operation.row.id)} token={token} orgId={orgId}
      row={operation.row} revision={revision} cancel={() => setOperation(undefined)}
      done={message => { setOperation(undefined); setNotice(message); onChange(); }}/> : operation && <OperationForm key={operation.kind + operation.row.id} token={token} orgId={orgId}
      operation={operation} records={records} cancel={() => setOperation(undefined)}
      done={message => { setOperation(undefined); setNotice(message); onChange(); }}/>}
    {adjusting && <BalanceAdjustment key={postingKey} name={String(adjusting.name)} current={String(adjusting.balance_exact)}
      stale={!latestAccount?.is_active || latestAccount.balance_exact !== adjusting.balance_exact}
      busy={busy} onSave={adjustBalance} onCancel={() => { setAdjusting(null); setError(""); }}/>}
    {showForm && <section className="panel ws-card">
      <h2>{posting ? isBill ? "Pay bill" : "Record receipt" : editing ? "Edit " + title : "Add " + title}</h2>
      {prior > 0 && <p>{String(editing?.name ?? editing?.source_name)} · {currency(prior)} already recorded</p>}
      <form key={String(editing?.id ?? "new")} className="ws-form" onSubmit={save}>
        {kind === "accounts" && <>
          <label>Account name<input name="name" defaultValue={value("name")} placeholder="Current account" required /></label>
          <label>Account type<select name="account_type" defaultValue={value("account_type","bank")}>
            <option value="bank">Bank</option><option value="cash">Cash</option><option value="other">Other</option></select></label>
          {editing && <p className="ws-help">Current balance {currency(Number(editing.balance))}. Use Adjust balance for a correction today. Edit the opening amount only to correct the starting figure.</p>}
          <label>Opening balance (₹)<input name="opening_balance" type="number" step="0.01" defaultValue={value("opening_balance","0")} required /></label>
          <label>Opening date<input name="opening_date" type="date" max={today()} defaultValue={value("opening_date",today())} required /></label>
          <label>Active<select name="is_active" defaultValue={value("is_active","true")}><option value="true">Yes</option><option value="false">No</option></select></label>
        </>}
        {kind === "transactions" && <>
          <label>Movement<select name="transaction_type" value={direction} onChange={e => { setDirection(e.target.value); setSelectedCategory(""); }}>
            <option value="inflow">Money received</option><option value="outflow">Money spent</option></select></label>
          <label>Cash account<select name="account_id" defaultValue={value("account_id")} required>
            <option value="" disabled>Select account</option>
            {activeAccounts.map(a => <option key={String(a.id)} value={String(a.id)}>{a.name} · {currency(a.balance)}</option>)}
          </select></label>
          {activeAccounts.length === 0 && <p className="ws-help">Create an active cash account first. <button type="button" className="ws-link" onClick={() => onNavigate("accounts")}>Open cash accounts</button></p>}
          <CategoryField key={direction} token={token} orgId={orgId} movement={direction}
            value={selectedCategory} onChange={setSelectedCategory} quickPicks/>
          <label>Amount (₹)<input name="amount" type="number" min="0.01" step="0.01" defaultValue={value("amount")} required /></label>
          <label>Transaction date<input name="transaction_date" type="date" max={today()} defaultValue={value("transaction_date",today())} required /></label>
          <label>Note (optional)<input name="description" maxLength={500} defaultValue={value("description")} /></label>
        </>}
        {isReceipt && !prior && <>
          <label>Customer or source<input name="source_name" defaultValue={value("source_name")} placeholder="e.g. Gupta Traders" required maxLength={150}/></label>
          <label>Payment type<select name="source_type" defaultValue={value("source_type","invoice")}>
            {!["invoice","milestone","other"].includes(value("source_type","invoice")) && <option>{value("source_type")}</option>}
            <option value="invoice">Invoice</option><option value="milestone">Milestone</option><option value="other">Other</option>
          </select></label>
          <label>Amount (₹)<input name="amount" type="number" min="0.01" step="0.01" value={total} onChange={e => setTotal(e.target.value)} required /></label>
          <label>Issue date (optional)<input name="issued_date" type="date" defaultValue={value("issued_date")} /></label>
          <label>Due date<input name="due_date" type="date" defaultValue={value("due_date",today())} required /></label>
          <label>Expected receipt date<input name="expected_date" type="date" defaultValue={value("expected_date",today())} required /></label>
          <label>Status<select name="status" value={paymentStatus} onChange={e => setPaymentStatus(e.target.value)}>
            <option value="pending">Pending</option><option value="received">Received</option><option value="cancelled">Cancelled</option></select></label>
          {previousHistory && paymentStatus === "received" && <label>Actual receipt date<input name="received_date" type="date" max={today()} defaultValue={value("received_date",today())} required /></label>}
          <label>Note (optional)<input name="notes" maxLength={500} defaultValue={value("notes")} /></label>
        </>}
        {isBill && !prior && <>
          <label>Bill or budget name<input name="name" defaultValue={value("name")} required maxLength={150}/></label>
          <CategoryField token={token} orgId={orgId} movement="outflow"
            value={selectedCategory} onChange={setSelectedCategory}/>
          <label>Amount (₹)<input name="planned_amount" type="number" min="0.01" step="0.01" value={total} onChange={e => setTotal(e.target.value)} required /></label>
          <label>Due date<input name="due_date" type="date" value={plan.due} onChange={e=>setPlan({...plan,due:e.target.value})} required /></label>
          <label>Priority<select name="priority" defaultValue={value("priority","normal")}>
            {["normal","high","critical","optional"].map(p => <option key={p}>{p}</option>)}</select></label>
          <label>Schedule<select name="is_recurring" value={String(recurring)} onChange={e => setRecurring(e.target.value === "true")}>
            <option value="false" disabled={!!editing?.series_id}>One-time</option><option value="true" disabled={!!editing && !editing.is_recurring || paymentStatus !== "planned" && !editing}>Monthly</option></select></label>
          <label>Status<select name="status" value={paymentStatus} onChange={e => {
            setPaymentStatus(e.target.value);
            if (!editing && e.target.value !== "planned") setRecurring(false);
          }}><option value="planned">Planned</option><option value="paid">Paid</option><option value="cancelled">Cancelled</option></select></label>
          {monthsEnabled && <>
            <label>Monthly bills (including this one)<input type="number" name="months" min="2" max="12" step="1" required value={plan.months || ""} onChange={e=>setPlan({...plan, months:Number(e.target.value)})}/></label>
            <p className="ws-help">Each month gets its own bill. You can pay or edit each one separately.</p>
          </>}
        </>}
        {isBill && !prior && paymentStatus === "planned" &&
          <BillCheck key={postingKey} token={token} orgId={orgId} revision={revision} replaceBill={editing ? Number(editing.id) : undefined}
            draft={{...plan,cost:total,months:monthsEnabled ? plan.months : 1}}
            change={update => { if (update.cost !== undefined) setTotal(update.cost); setPlan({...plan,...update}); }}/>}
        {previousHistory && <p className="ws-help">Historical record. Changes here do not move money or modify past transactions.</p>}
        {posting && <fieldset className="posting-box">
          <legend>{isBill ? "Payment details" : "Receipt details"}</legend>
          <div className="ws-form">
            <label>{isBill ? "Pay from" : "Deposit into"}<select name="cash_account" required defaultValue="">
              <option value="" disabled>Choose account</option>
              {activeAccounts.map(a => <option key={String(a.id)} value={String(a.id)}>{a.name} · {currency(a.balance)}</option>)}
            </select></label>
            <label>{isBill ? "Payment date" : "Actual receipt date"}<input type="date" name="date_paid" required max={today()} defaultValue={today()}/></label>
            <label>Amount to record<select value={partial ? "part" : "full"} onChange={e => setPartial(e.target.value === "part")}>
              <option value="full">Full balance · {currency(remaining || 0)}</option>
              <option value="part">Partial payment</option>
            </select></label>
            {partial && <label>Instalment (₹)<input type="number" name="instalment" required min="0.01" step="0.01" max={remaining}/></label>}
          </div>
          {!activeAccounts.length ? <p className="ws-help">Create an active cash account first. <button type="button" className="ws-link" onClick={() => onNavigate("accounts")}>Open cash accounts</button></p> :
            <p className="ws-help">Saving creates one linked {isBill ? "expense" : "inflow"}. Check the account and amount before saving. Linked entries are locked.</p>}
        </fieldset>}
        <div className="ws-form-actions"><ProgressButton busy={busy} pending="Saving…" disabled={posting && !activeAccounts.length}>{posting ? isBill ? "Record payment" : "Record receipt" : "Save " + title}</ProgressButton>
          <button type="button" className="ws-secondary" onClick={() => setShowForm(false)}>Cancel</button></div>
      </form>
    </section>}
    {isBill && <BudgetReview token={token} orgId={orgId} revision={revision}/>}
    {loading ? <Skeleton kind="records" label="Loading records…"/> : !records.length ? <p className="ws-help">No records yet. Add your first {title} above.</p> :
      <RecordList preset={preset} kind={kind} records={kind === "transactions" ? records.map(r => ({
        ...r, account_name: accounts.find(a => a.id === r.account_id)?.name ?? null,
      })) : records} actions={r => {
        if (r.is_adjustment) return <span className="ws-help">Balance correction</span>;
        if (r.payment_id || r.budget_id) return <>
          <span className="ws-help">{r.budget_id ? "Linked bill #" + r.budget_id : "Linked receipt #" + r.payment_id}</span>
          {canAdjust && <button className="ws-link" onClick={() => manage("reverse", r)}>Reverse instalment</button>}
        </>;
        const manageSeries = isBill && canAdjust && r.series_id ?
          <button className="ws-chip" onClick={() => manage("series", r)}>Manage series</button> : null;
        const linked = Number(r.settled_amount) > 0;
        if (isBill && r.status === "voided") return <><span className="ws-help">Payment reversed</span>{manageSeries}</>;
        if (!isBill && linked && r.status === finalStatus) return <span className="ws-help">Settled</span>;
        const payable = (isBill && r.status === "planned") || (isReceipt && r.status === "pending");
        return <>
          {manageSeries}
          {isBill && canAdjust && !r.series_id && r.is_recurring && payable && !linked &&
            <button className="ws-chip" onClick={() => manage("group", r)}>Group monthly bills</button>}
          {kind === "transactions" && canAdjust && <button className="ws-link" onClick={() => manage("match",r)}>Match record</button>}
          {kind === "accounts" && canAdjust && r.is_active && String(r.opening_date) <= today() &&
            <button className="ws-chip adjust-action" disabled={busy} onClick={() => openAdjustment(r)}>Adjust balance</button>}
          {payable && <button className="ws-chip" disabled={busy} onClick={() => open(r, true)}>{isBill ? "Pay" : "Receive"}</button>}
          {isBill && linked && <button className="ws-link danger" disabled={busy} onClick={() => voidBill(r)}>Void bill</button>}
          {!linked && <>
            <button className="ws-link" disabled={busy} onClick={() => open(r)}>Edit</button>
            <button className="ws-link danger" disabled={busy} onClick={() => remove(r)}>Delete</button>
          </>}
        </>;
      }}/>}
  </>;
}

function Summary({ token, orgId, revision, onNavigate, dark, forecast = false }: {
  token: string; orgId: number; revision: number; onNavigate: (page: Page, filter?: Query) => void; dark: boolean; forecast?: boolean;
}) {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [projection, setProjection] = useState<Forecast | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const api = workspaceClient(token);
    api.get<{ dashboard: Dashboard; forecast: Forecast }>(`/workspaces/${orgId}/summary`)
      .then(({ data }) => {
        if (active) { setDashboard(data.dashboard); setProjection(data.forecast); setError(""); }
      })
      .catch(e => { if (active) setError(errorMessage(e)); });
    return () => { active = false; };
  }, [token, orgId, revision]);
  if (error) return <div className="ws-alert" role="alert">{error}</div>;
  if (!dashboard || !projection) return <Skeleton kind="overview" label="Loading cash position…"/>;
  if (!forecast) return <Overview dashboard={dashboard} forecast={projection} dark={dark} go={onNavigate}/>;
  const gap = Number(projection.maximum_funding_gap);
  const metrics = [
    ["Cash today", projection.opening_balance, "Opening balance"], ["Expected receipts", projection.total_inflow, "Pending payments"],
    ["Scheduled expenses", projection.total_outflow, "Upcoming bills"], ["Projected closing cash", projection.closing_balance, "After scheduled activity"],
  ] as const;
  return <>

    <div className="metrics-grid">{metrics.map(([name, amount, detail]) => <MetricCard key={name}
      label={name} value={currency(amount)} detail={detail} />)}</div>
    <div className="ws-chart-full">
      <section className="panel">
        <div className="panel-heading"><div><h2>Future cash balance</h2><p>Scheduled future cash movements</p></div><ChartNoAxesCombined size={22}/></div>
        <CashFlowChart forecast={projection} dark={dark}/>
      </section>
    </div>
    <section className={`ws-risk ${gap > 0 ? "ws-risk-warning" : ""}`}>
      <div><strong>{gap > 0 ? "Cash shortage expected" : "No shortage in the current schedule"}</strong>
        <p>{gap > 0 ? `Up to ${currency(gap)} extra may be needed${projection.first_shortage_date ? ` from ${formatDate(projection.first_shortage_date)}` : ""}.`
          : "Your scheduled cash balance stays non-negative."}</p></div>
      <button className="ws-secondary" onClick={() => onNavigate("Decision Lab")}><Target size={16}/> Explore decisions</button>
    </section>
    <CashSchedule forecast={projection} go={onNavigate}/>
  </>;
}

function Decision({ token, orgId, revision, onNavigate, dark, writable }: {
  writable: boolean;
  token: string; orgId: number; revision: number; onNavigate: (page: Page) => void; dark: boolean;
}) {
  const [payments, setPayments] = useState<FinancialRecord[]>([]);
  const [loadedRevision, setLoadedRevision] = useState(-1);
  const [retry, setRetry] = useState(0);
  const [delays, setDelays] = useState<Record<number, number>>({});
  const [bills, setBills] = useState<FinancialRecord[]>([]);
  const [locks, setLocks] = useState<number[]>([]);
  const [approved, setApproved] = useState(0);
  const [extension, setExtension] = useState(7);
  const [requested, setRequested] = useState<PaymentDelay[] | null>(null);
  const [comparison, setComparison] = useState<{ result: MultipleDelayScenario; revision: number } | null>(null);
  const [error, setError] = useState("");
  const busy = Boolean(requested?.length && comparison?.revision !== revision);
  const loading = loadedRevision !== revision;
  const result = comparison?.result;

  useEffect(() => {
    let active = true;
    const api = workspaceClient(token);
    Promise.all([api.get<FinancialRecord[]>(`/workspaces/${orgId}/expected-payments`),
      api.get<FinancialRecord[]>(`/workspaces/${orgId}/budgets`)]).then(([{data}, schedule]) => {
      if (!active) return;
      const pending = data.filter(p => p.status === "pending");
      const ids = new Set(pending.map(p => Number(p.id)));
      setBills(schedule.data);
      setLocks(previous => previous.filter(id => schedule.data.some(b => b.id === id && b.status === "planned")));
      setPayments(pending);
      setDelays(previous => Object.fromEntries(Object.entries(previous).filter(([id]) => ids.has(Number(id)))));
      setRequested(previous => previous?.filter(d => ids.has(d.payment_id)) ?? null);
      setLoadedRevision(revision);
      setError("");
    }).catch(e => { if (active) setError(errorMessage(e)); });
    return () => { active = false; };
  }, [token, orgId, revision, retry]);

  // Recalculate only a previously submitted scenario after ledger changes.
  // Editing or resetting its inputs cancels any outstanding response.
  useEffect(() => {
    if (loading || !requested?.length) return;
    let active = true;
    workspaceClient(token).post<MultipleDelayScenario>(
      `/workspaces/${orgId}/simulate-delays`, { delays: requested, max_extension_days: extension, locked_bill_ids: locks }
    ).then(({ data }) => {
      if (active) setComparison({ result: data, revision });
    }).catch(e => {
      if (active) { setComparison(null); setRequested(null); setError(errorMessage(e)); }
    });
    return () => { active = false; };
  }, [token, orgId, revision, requested, loading, extension, locks]);

  function changeDelays(next: Record<number, number>) {
    setDelays(next); setRequested(null); setComparison(null);
    if (!loading) setError("");
  }

  function simulate() {
    const selected = Object.entries(delays).filter(([, days]) => days > 0)
      .map(([id, days]) => ({ payment_id: Number(id), delay_days: days }));
    if (!selected.length) { setError("Select at least one payment and enter a delay."); return; }
    setComparison(null); setError(""); setRequested(selected);
  }
  return <>
    <p className="ws-intro">Explore what happens if customers pay late. Your actual records stay unchanged.</p>
    <section className="panel ws-card"><h2>1. Choose payment delays</h2>
      {loading && (error
        ? <button className="ws-link" onClick={() => { setError(""); setRetry(n => n + 1); }}>Retry loading payments</button>
        : <p className="ws-help">Updating payments…</p>)}
      {!payments.length && !loading ? <p className="ws-help">Add a pending customer payment first. <button className="ws-link" onClick={() => onNavigate("expected-payments")}>Open customer payments</button></p> :
        payments.map(p => <div className="ws-delay" key={String(p.id)}>
          <div><strong>{String(p.source_name)}</strong><small>{currency(String(p.remaining_amount ?? p.amount))} · Due {formatDate(String(p.due_date))}</small>
            <div className="ws-actions">{[0, 7, 15, 30].map(days => <button key={days}
              className={delays[Number(p.id)] === days ? "ws-chip selected" : "ws-chip"}
              onClick={() => changeDelays({ ...delays, [Number(p.id)]: days })}>
              {days === 0 ? "On time" : `+${days} days`}</button>)}</div></div>
          <label>Delay (days)<input type="number" min={0} max={90} step={1} value={delays[Number(p.id)] ?? 0}
            onChange={e => changeDelays({ ...delays, [Number(p.id)]: Math.max(0, Math.min(90, Math.trunc(Number(e.target.value)) || 0)) })}/></label>
        </div>)}
      <ExtensionLimit value={extension} onChange={days => { setExtension(days); changeDelays(delays); }}/>
      <BillLocks bills={bills} locks={locks} disabled={!extension} onChange={ids => { setLocks(ids); changeDelays(delays); }}/>
      {requested?.length === 0 && <p role="status">The selected payments are no longer pending. Choose another payment.</p>}
      {error && <div className="ws-alert" role="alert">{error}</div>}
      <div className="ws-actions"><ProgressButton busy={busy && !loading} pending="Calculating…" disabled={loading || !payments.length} onClick={simulate}>
        <FlaskConical size={16}/> Compare cash impact</ProgressButton>
        <button className="ws-secondary" onClick={() => { setExtension(7); setLocks([]); changeDelays({}); }}>Reset</button></div>
    </section>
    {!!requested?.length && result && <section className="panel ws-card ws-decision-result"
      style={{ visibility: comparison.revision === revision ? "visible" : "hidden" }}>
      <h2>2. Review the impact</h2>
      <CashFlowChart forecast={result.scenario} baseline={result.baseline} dark={dark}/>
      <div className={`ws-risk ${result.has_shortage ? "ws-risk-warning" : ""}`}>
        <div><strong>{result.has_shortage ? "Your cash may fall short" : "Your scheduled cash covers the bills"}</strong>
          <p>{result.has_shortage ? "Review the affected bills below before changing any payment dates."
            : "This scenario shows no negative cash balance for the scheduled events."}</p></div>
      </div>
      <div className="ws-metrics">
        <article className="ws-metric"><small>Extra funding needed</small><strong>{currency(result.additional_funding_gap)}</strong></article>
        <article className="ws-metric"><small>Scenario funding gap</small><strong>{currency(result.scenario.maximum_funding_gap)}</strong></article>
        <article className="ws-metric"><small>First shortage</small><strong>{result.scenario.first_shortage_date ? formatDate(result.scenario.first_shortage_date) : "None"}</strong></article>
      </div>
      <p className="ws-help">Current gap {currency(result.baseline.maximum_funding_gap)} → scenario gap {currency(result.scenario.maximum_funding_gap)}.</p>
      <h3>Newly affected bills</h3>
      {result.newly_affected_obligations.length ? result.newly_affected_obligations.map(b =>
        <div className="ws-delay" key={b.event_id}><div><strong>{b.name}</strong><small>{formatDate(b.date)} · {b.priority}</small></div>
          <b>{currency(b.unfunded_amount)} unfunded</b></div>) : <p className="ws-help">No additional bills became unfunded.</p>}
      <p className="ws-help"><CircleHelp size={15}/> Review affected bills and discuss any date changes with suppliers before acting.</p>
    </section>}
    {comparison?.revision === revision && !!requested?.length && <PaymentPlan result={comparison.result}
      access={writable ? {token, orgId, saved: () => setApproved(n => n+1)} : undefined}/>}
    <AuditTrail token={token} orgId={orgId} revision={revision+approved} approvals/>
  </>;
}
