import { useEffect, useState, type FormEvent } from "react";
import axios from "axios";
import { Bell, History } from "lucide-react";
import { currency, formatDate } from "../lib/format";
import { workspaceClient, type FinancialRecord as Row } from "../services/workspaceApi";
import type { WorkspacePage } from "./workspaceNavigation";
import type { PaymentPlan } from "../types/finance";
import "./Operations.css";

type Access = { token: string; orgId: number };
type ActivityItem = {id: number; action: string; when: string; who: string; detail: Record<string, unknown>};
type Message = {id: string; text: string; amount: number; read: boolean; section: WorkspacePage};
const path = (id: number) => "/workspaces/" + id;
function errorText(e: unknown) {
  const detail = axios.isAxiosError(e) && e.response?.data?.detail;
  return typeof detail === "string" ? detail : "Couldn’t complete this request. Check your entries and try again.";
}

export function Alerts({ token, orgId, userId, revision, writable, refresh, navigate }: Access & {
  userId: number;
  revision: number; writable: boolean; refresh: () => void; navigate: (page: WorkspacePage) => void;
}) {
  const preference = "arthora-notifications-" + userId + "-" + orgId;
  const [notify, setNotify] = useState(() => localStorage.getItem(preference) === "yes");
  const [delivery, setDelivery] = useState("");
  async function toggleNotifications() {
    try {
      if (!notify && await Notification.requestPermission() !== "granted") {
        setDelivery("Browser permission is off. Alerts remain available here.");
        return;
      }
      localStorage.setItem(preference, notify ? "no" : "yes");
      setNotify(!notify); setDelivery("");
    } catch { setDelivery("Use the alert list on this device."); }
  }
  const [items, setItems] = useState<Message[]>([]);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const [rolled, setRolled] = useState("");
  useEffect(() => {
    const update = () => { if (!document.hidden || notify) setTick(n => n + 1); };
    const timer = window.setInterval(update, 60000);
    document.addEventListener("visibilitychange", update);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", update); };
  }, [notify]);
  useEffect(() => {
    let active = true;
    const api = workspaceClient(token);
    async function load() {
      const month = new Date().toLocaleDateString("sv-SE", {timeZone:"Asia/Kolkata"}).slice(0,7);
      if (writable && rolled !== month) {
        const { data } = await api.post(path(orgId) + "/series/roll");
        if (!active) return;
        setRolled(month);
        if (data.added) refresh();
        return;
      }
      const { data } = await api.get<Message[]>(path(orgId) + "/alerts");
      if (!active) return;
      setItems(data); setError("");
      if (notify && "Notification" in window && Notification.permission === "granted" &&
          localStorage.getItem(preference) === "yes") {
        const key = preference + "-delivered";
        try {
          const seen = new Set<string>(JSON.parse(localStorage.getItem(key) ?? "[]"));
          const fresh = data.filter(a => !a.read && !seen.has(a.id));
          if (fresh.length) {
            // No financial details on the device lock screen.
            new Notification("Arthora", {body:"You have new workspace alerts.", tag:preference});
          }
          localStorage.setItem(key, JSON.stringify(data.map(a => a.id)));
        } catch { setDelivery("Desktop notifications unavailable. Check alerts here."); }
      }
    }
    load().catch(e => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, [token, orgId, revision, tick, writable, rolled, refresh, notify, preference]);
  async function mark(item: Message) {
    try {
      await workspaceClient(token).post(path(orgId) + "/alerts/" + item.id + "/read");
      setTick(n => n + 1);
    } catch (e) { setError(errorText(e)); }
  }
  const count = items.filter(a => !a.read).length;
  if (!items.length && !error && !notify) return null;
  return <div className="op-alerts">
    <button className="ws-chip" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
      <Bell size={15}/> {count ? count + (count === 1 ? " unread alert" : " unread alerts") : "Current alerts"} · {items.length} active
    </button>
    {error && <span role="alert">{error} <button className="ws-link" onClick={() => setTick(n => n+1)}>Retry</button></span>}
    {expanded && <div className="panel">
      {items.map(a => <div key={a.id} className="plan-head plan-bill">
        <button className="ws-link" onClick={() => { setExpanded(false); navigate(a.section); }}>
          {a.text} · {currency(a.amount)} →</button>
        {a.read ? <small>Read</small> : <button className="ws-secondary" onClick={() => mark(a)}>Mark as read</button>}
      </div>)}
      <p className="ws-help">Resolved alerts clear automatically. New amounts appear as unread.</p>
      {"Notification" in window && <button className="ws-link" onClick={toggleNotifications}>
        {notify ? "Turn off browser notifications" : "Notify me while Arthora is open"}</button>}
      {delivery && <p className="ws-help" role="status">{delivery}</p>}
    </div>}
  </div>;
}

function Details({ data }: {data: unknown}) {
  if (!data || typeof data !== "object") return <span>{data == null ? "—" : typeof data === "boolean" ? (data ? "Yes" : "No") : String(data)}</span>;
  return <dl className="op-data">{Object.entries(data).map(([name, value]) =>
    <div key={name}><dt>{Array.isArray(data) ? "#" + (Number(name)+1) : name.replaceAll("_", " ")}</dt>
      <dd>{value != null && /^(amount|settled_amount|planned_amount|original_gap|remaining_gap|unfunded_amount|gap_reduction|closing_balance|opening_balance)$/.test(name)
        ? currency(Number(value)) : <Details data={value}/>}</dd></div>)}</dl>;
}

export function Activity({ token, orgId, revision, approvals = false }: Access & {revision: number; approvals?: boolean}) {
  const [opened, setOpened] = useState(false);
  const [page, setPage] = useState<number[]>([]);
  const [result, setResult] = useState<{items: ActivityItem[]; before: number | null}>();
  const [error, setError] = useState("");
  useEffect(() => {
    if (!opened) return;
    let active = true;
    workspaceClient(token).get(path(orgId) + "/activity", { params: { approvals, before: page.at(-1) } })
      .then(({data}) => { if (active) { setResult(data); setError(""); } })
      .catch(e => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, [opened, token, orgId, page, approvals, revision]);
  return <div className="op-history">
    <button className="ws-secondary" aria-expanded={opened} onClick={() => setOpened(!opened)}>
      <History size={16}/> {approvals ? "Approval history" : "Activity history"}</button>
    {opened && <section className="panel">
      {error ? <p role="alert">{error}</p> : !result ? <p>Loading…</p> : <>
        {!result.items.length && <p className="ws-help">No history recorded yet.</p>}
        {result.items.map(a => <details className="plan-details" key={a.id}>
          <summary>{a.action} · {a.who} · {new Date(a.when).toLocaleString("en-IN")}
            {a.detail.reason ? " · " + String(a.detail.reason) : ""}</summary><Details data={a.detail}/>
        </details>)}
        <div className="ws-actions">
          {!!page.length && <button className="ws-link" onClick={() => setPage(page.slice(0,-1))}>← Newer</button>}
          {result.before && <button className="ws-link" onClick={() => setPage([...page, result.before!])}>Older →</button>}
        </div>
      </>}
    </section>}
  </div>;
}

export function Approve({ token, orgId, plan, choice, saved }: Access & {
  plan: PaymentPlan; choice: string; saved: () => void;
}) {
  const [state, setState] = useState("ready");
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const note = new FormData(e.currentTarget).get("note");
    setState("saving"); setError("");
    try {
      await workspaceClient(token).post(path(orgId) + "/approvals", { request: plan.request, snapshot: plan.snapshot, choice, note });
      setState("saved"); saved();
    } catch (e) { setState("confirm"); setError(errorText(e)); }
  }
  if (state === "saved") return <p className="positive" role="status">Approval saved. Your ledger is unchanged.</p>;
  return state === "ready" ? <button className="ws-secondary" onClick={() => setState("confirm")}>Review approval</button> :
    <form onSubmit={submit} className="op-inline">
      <label>Decision note (optional)<input name="note" maxLength={300}/></label>
      <p className="ws-help">Save this plan in approval history. You still need to agree dates and update your records separately.</p>
      {error && <p role="alert">{error}</p>}
      <div className="ws-actions">
        <button className="ws-primary" disabled={state === "saving"}>Approve plan</button>
        <button type="button" className="ws-link" disabled={state === "saving"} onClick={() => setState("ready")}>Cancel</button>
      </div>
    </form>;
}

export type Operation = { kind: "reverse" | "match" | "series" | "group"; row: Row };
export function OperationForm({ token, orgId, operation, records, cancel, done }: Access & {
  operation: Operation; records: Row[]; cancel: () => void; done: (message: string) => void;
}) {
  const { kind, row } = operation;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [matches, setMatches] = useState<Row[]>();
  const receipt = row.transaction_type === "inflow";
  const source = receipt ? "expected-payments" : "budgets";
  useEffect(() => {
    if (kind !== "match") return;
    let active = true;
    workspaceClient(token).get<Row[]>(path(orgId)+"/"+source).then(({data}) => {
      if (active) setMatches(data.filter(r => !Number(r.settled_amount) &&
        (receipt ? r.status === "received" && r.received_date === row.transaction_date : r.status === "paid") &&
        Number(r.amount ?? r.planned_amount) === Number(row.amount)));
    }).catch(e => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, [kind, orgId, source, receipt, token, row]);
  const series = kind === "series";
  const group = kind === "group";
  const choices = records.filter(r => r.is_recurring && !r.series_id && r.status === "planned" && !Number(r.settled_amount));
  const label = {series:"Manage monthly schedule", group:"Group existing monthly bills",
    match:"Match historical record", reverse:"Reverse one instalment"}[kind];
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values = new FormData(e.currentTarget);
    const api = workspaceClient(token);
    setBusy(true); setError("");
    try {
      let message;
      if (series) {
        const { data } = await api.put(path(orgId)+"/budgets/"+row.id+"/series", {
          ...Object.fromEntries(values), rolling: values.has("rolling"), version: row.series_version,
        });
        message = data.updated + " bills updated, " + data.added + " added.";
      } else if (group) {
        await api.post(path(orgId)+"/series/group", {ids:[row.id, ...values.getAll("ids").map(Number)]});
        message = "Bills grouped. Select Manage series to change or extend the schedule.";
      } else {
        await api.post(path(orgId)+"/transactions/"+row.id+"/"+kind, {
          reason: values.get("reason"), confirmed_amount: row.amount,
          ...(kind === "match" ? {kind:source, source_id:Number(values.get("source_id"))} : {})
        });
        message = kind === "match" ? "Matched without moving cash." : "Instalment reversed. Record the correct amount under " +
          (receipt ? "Customer payments." : "Budgets & bills.");
      }
      done(message);
    } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  }
  return <section className="panel ws-card op-form">
    <h2>{label}</h2>
    <p>{String(row.name ?? row.description ?? row.category)} · {formatDate(String(row.due_date ?? row.transaction_date))} · {currency(Number(row.planned_amount ?? row.amount))}</p>
    {row.account_name && <p className="ws-help">Account · {String(row.account_name)}</p>}
    <form className="ws-form" onSubmit={submit}>
      {series ? <>
        <label>Apply changes to<select name="scope" defaultValue="following">
          <option value="following">This and later unpaid bills</option><option value="all">All unpaid bills</option>
          <option value="new">New occurrences only</option></select></label>
        <label>Bill name<input required name="name" defaultValue={String(row.series_name)} maxLength={150}/></label>
        <label>Category<input required name="category" defaultValue={String(row.series_category)} maxLength={100}/></label>
        <label>Amount (₹)<input required type="number" min="0.0001" step="0.0001" name="amount" defaultValue={String(row.series_amount)}/></label>
        <label>Due day of month<input type="number" required name="day" defaultValue={Number(row.series_day)} min="1" max="31"/></label>
        <label>Priority<select name="priority" defaultValue={String(row.series_priority)}>
          {["critical","high","normal","optional"].map(p => <option key={p}>{p}</option>)}</select></label>
        <label>Extra months from {formatDate(String(row.series_next_month))}<input name="append_months" required type="number" min="0" max="12" defaultValue="0"/></label>
        <label className="op-check"><input type="checkbox" name="rolling" defaultChecked={!!row.series_rolling}/>Automatically extend to 12 months</label>
        <p className="ws-help">Paid, partly paid and cancelled bills stay as recorded. Short months use their last day. Automatic extension adds missing future months when an editor opens the workspace. Turning it off keeps bills already created.</p>
      </> : group ? <>
        <p className="ws-help">Select other occurrences of this bill, one per month. The latest bill supplies the template. Existing amounts and dates stay unchanged.</p>
        {choices.filter(r => r.id !== row.id).map(r => <label key={String(r.id)} className="op-check">
          <input type="checkbox" name="ids" value={String(r.id)}/>{String(r.name)} · {formatDate(String(r.due_date))} · {currency(Number(r.planned_amount))}
        </label>)}
      </> : <>
        {kind === "match" ? <>
          <p className="ws-help">Choose a previously completed record for this exact amount. Matching locks the entry without moving money again.</p>
          {!matches ? <p>Looking up eligible records…</p> : matches.length ? <label>Historical record<select name="source_id" required defaultValue="">
            <option disabled value="">Select a record</option>
            {matches.map(r => <option key={String(r.id)} value={String(r.id)}>#{String(r.id)} · {String(r.name ?? r.source_name)} · Due {formatDate(String(r.due_date))}</option>)}
          </select></label> : <p className="ws-help">No unlinked {receipt ? "receipts with this amount and receipt date" : "paid bills with this amount"}.</p>}
        </> : <p className="ws-help">This removes only this entry from balances and reports and reopens the amount due. The original stays in history. No bank transfer or refund is made.</p>}
        <label>Reason<input required name="reason" maxLength={300} placeholder="Why are you making this change?"/></label>
      </>}
      {error && <p role="alert">{error}</p>}
      <div className="ws-form-actions">
        <button className="ws-primary" disabled={busy || (kind === "match" && !matches?.length)}>{series ? "Save schedule" : group ? "Group bills" : kind === "match" ? "Confirm match" : "Confirm reversal"}</button>
        <button className="ws-secondary" type="button" disabled={busy} onClick={cancel}>Cancel</button>
      </div>
    </form>
  </section>;
}
