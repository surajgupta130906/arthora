import { useEffect, useState, type FormEvent } from "react";
import { workspaceClient, type WorkspaceIdentity, type FinancialRecord, type RecordKind } from "../services/workspaceApi";

const kinds: RecordKind[] = ["accounts", "transactions", "expected-payments", "budgets"];
const fields: Record<RecordKind, { key: string; label: string; type?: string; options?: string[]; optional?: boolean }[]> = {
  accounts: [
    { key: "name", label: "Account name" },
    { key: "account_type", label: "Type", options: ["bank", "cash", "other"] },
    { key: "opening_balance", label: "Opening balance", type: "number" },
    { key: "opening_date", label: "Opening date", type: "date" },
    { key: "is_active", label: "Active", options: ["true", "false"] },
  ],
  transactions: [
    { key: "account_id", label: "Account ID", type: "number" },
    { key: "transaction_type", label: "Type", options: ["inflow", "outflow"] },
    { key: "category", label: "Category" },
    { key: "amount", label: "Amount", type: "number" },
    { key: "transaction_date", label: "Date", type: "date" },
    { key: "description", label: "Description", optional: true },
  ],
  "expected-payments": [
    { key: "source_name", label: "Customer or source" },
    { key: "source_type", label: "Source type" },
    { key: "amount", label: "Amount", type: "number" },
    { key: "due_date", label: "Due date", type: "date" },
    { key: "expected_date", label: "Expected date", type: "date" },
    { key: "issued_date", label: "Issue date", type: "date", optional: true },
    { key: "status", label: "Status", options: ["pending", "received", "cancelled"] },
    { key: "received_date", label: "Received date", type: "date", optional: true },
    { key: "notes", label: "Notes", optional: true },
  ],
  budgets: [
    { key: "name", label: "Obligation" },
    { key: "category", label: "Category" },
    { key: "planned_amount", label: "Amount", type: "number" },
    { key: "due_date", label: "Due date", type: "date" },
    { key: "priority", label: "Priority", options: ["normal", "high", "critical", "optional"] },
    { key: "is_recurring", label: "Recurring", options: ["false", "true"] },
    { key: "status", label: "Status", options: ["planned", "paid", "cancelled"] },
  ],
};

function message(error: unknown) {
  if (typeof error === "object" && error && "response" in error) {
    const response = (error as { response?: { data?: { detail?: unknown } } }).response;
    if (typeof response?.data?.detail === "string") return response.data.detail;
  }
  return "The request could not be completed. Check the connection and input.";
}

export default function WorkspaceApp({ onBack }: { onBack: () => void }) {
  const [token, setToken] = useState(() => sessionStorage.getItem("arthora-session") ?? "");
  const [identity, setIdentity] = useState<WorkspaceIdentity | null>(null);
  const [register, setRegister] = useState(false);
  const [kind, setKind] = useState<RecordKind>("accounts");
  const [orgId, setOrgId] = useState<number | null>(null);
  const [records, setRecords] = useState<FinancialRecord[]>([]);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<FinancialRecord | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;
    workspaceClient(token).get<WorkspaceIdentity>("/auth/me").then(({ data }) => {
      if (!active) return;
      setIdentity(data);
      setOrgId(current => current ?? data.workspaces[0]?.id ?? null);
    }).catch(() => {
      if (active) {
        sessionStorage.removeItem("arthora-session");
        setToken(""); setIdentity(null); setOrgId(null);
        setError("Your session has expired or could not be verified. Please sign in again.");
      }
    });
    return () => { active = false; };
  }, [token]);

  useEffect(() => {
    if (!token || !orgId || !identity) return;
    let active = true;
    setRecords([]);
    setEditing(null);
    workspaceClient(token).get<FinancialRecord[]>(`/workspaces/${orgId}/${kind}`).then(({ data }) => {
      if (active) setRecords(data);
    }).catch(e => { if (active) setError(message(e)); });
    return () => { active = false; };
  }, [token, orgId, kind, identity, reload]);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true); setError("");
    try {
      const { data } = await workspaceClient("").post<{ access_token: string }>(
        `/auth/${register ? "register" : "login"}`, values);
      sessionStorage.setItem("arthora-session", data.access_token);
      setToken(data.access_token);
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }

  async function addRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    for (const f of fields[kind]) {
      if (f.optional && values[f.key] === "") delete values[f.key];
    }
    setBusy(true); setError("");
    try {
      const api = workspaceClient(token);
      if (editing) await api.put(`/workspaces/${orgId}/${kind}/${editing.id}`, values);
      else await api.post(`/workspaces/${orgId}/${kind}`, values);
      form.reset(); setEditing(null); setReload(n => n + 1);
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }

  async function importCsv(file: File) {
    if (file.size > 1_000_000) { setError("CSV must be under 1 MB."); return; }
    setBusy(true); setError("");
    try {
      await workspaceClient(token).post(`/workspaces/${orgId}/transactions/import`, { csv_text: await file.text() });
      setReload(n => n + 1);
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }

  async function removeRecord(record: FinancialRecord) {
    if (!window.confirm("Delete this financial record?")) return;
    setError("");
    try {
      await workspaceClient(token).delete(`/workspaces/${orgId}/${kind}/${record.id}`);
      setEditing(null); setReload(n => n + 1);
    } catch (e) { setError(message(e)); }
  }

  async function logout() {
    try { await workspaceClient(token).post("/auth/logout"); }
    catch { setError("Local session cleared. Server revocation could not be confirmed."); }
    finally {
      sessionStorage.removeItem("arthora-session");
      setToken(""); setIdentity(null); setOrgId(null); setRecords([]);
    }
  }

  return <main className="workspace-editor">
    <section className="panel">
      <button className="text-button" onClick={onBack}>← Back to Arthora</button>
      <h1>Business workspace</h1>
      {error && <p role="alert">{error}</p>}
      {!token ? <>
        <h2>{register ? "Create an account" : "Sign in"}</h2>
        <form onSubmit={authenticate} className="workspace-form">
          <label>Email<input name="email" type="email" required /></label>
          <label>Password<input name="password" type="password" minLength={12} maxLength={128} required /></label>
          {register && <>
            <label>Full name<input name="full_name" maxLength={100} required /></label>
            <label>Business name<input name="organization_name" maxLength={150} required /></label>
          </>}
          <button className="primary-button" disabled={busy}>{register ? "Register" : "Sign in"}</button>
        </form>
        <button className="text-button" onClick={() => { setRegister(!register); setError(""); }}>
          {register ? "Already registered? Sign in" : "Create an account"}
        </button>
      </> : !identity ? <p>Loading workspace…</p> : <>
        <p>{identity.full_name} · {identity.email}</p>
        <label>Business <select value={orgId ?? ""} onChange={e => setOrgId(Number(e.target.value))}>
          {identity.workspaces.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}
        </select></label>
        <button className="text-button" onClick={logout}>Sign out</button>
      </>}
    </section>
    {identity && orgId && <>
      <WorkspaceIntelligence key={orgId} token={token} orgId={orgId} />
      <section className="panel">
        <h2>Financial records</h2>
        <div className="workspace-tabs">{kinds.map(k => <button key={k} className="text-button"
          aria-pressed={kind === k} onClick={() => { setKind(k); setError(""); }}>{k}</button>)}</div>
        {kind === "transactions" && <label>Import transaction CSV
          <input type="file" accept=".csv,text/csv" disabled={busy} onChange={e => {
            const file = e.target.files?.[0];
            if (file) void importCsv(file);
            e.target.value = "";
          }} />
        </label>}
        <form key={`${kind}-${editing?.id ?? "new"}`} onSubmit={addRecord} className="workspace-form">
          {fields[kind].map(f => <label key={f.key}>{f.label}
            {f.options ? <select name={f.key} defaultValue={String(editing?.[f.key] ?? f.options[0])}>{f.options.map(o => <option key={o}>{o}</option>)}</select>
              : <input name={f.key} type={f.type ?? "text"} step={f.type === "number" ? "any" : undefined} defaultValue={String(editing?.[f.key] ?? "")} required={!f.optional} />}
          </label>)}
          <button className="primary-button" disabled={busy}>{editing ? "Save changes" : "Add record"}</button>
          {editing && <button type="button" className="text-button" onClick={() => setEditing(null)}>Cancel edit</button>}
        </form>
      </section>
      <section className="panel"><h2>Saved records</h2>
        {records.length === 0 ? <p>No records yet.</p> :
          <div className="table-wrapper"><table><thead><tr>
            {["id", ...fields[kind].map(f => f.key)].map(k => <th key={k}>{k.replaceAll("_", " ")}</th>)}
            <th>Actions</th>
          </tr></thead><tbody>{records.map(r => <tr key={String(r.id)}>
            {["id", ...fields[kind].map(f => f.key)].map(k => <td key={k}>{String(r[k] ?? "—")}</td>)}
            <td><button className="text-button" onClick={() => setEditing(r)}>Edit</button>
              <button className="text-button" onClick={() => removeRecord(r)}>Delete</button></td>
          </tr>)}</tbody></table></div>}
      </section>
    </>}
  </main>;
}

function WorkspaceIntelligence({ token, orgId }: { token: string; orgId: number }) {
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setResult(null); setError(""); }, [orgId]);
  async function analyze() {
    setBusy(true); setError(""); setResult(null);
    try {
      const { data } = await workspaceClient(token).get<Record<string, unknown>>(
        `/workspaces/${orgId}/risk-intelligence`);
      setResult(data);
    } catch (e) { setError(message(e)); } finally { setBusy(false); }
  }
  return <section className="panel">
    <h2>Payment and liquidity risk</h2>
    <p>Estimate risk using this workspace's dated payment history.</p>
    <button className="primary-button" disabled={busy} onClick={analyze}>{busy ? "Analyzing…" : "Run analysis"}</button>
    {error && <p role="alert">{error}</p>}
    {result?.status === "insufficient_data" && <p>{String(result.reason)}</p>}
    {result?.status === "estimated" && <>
      <p>{String(result.limitations)}</p>
      <p>Simulated shortfall probability {((result.liquidity as { shortfall_probability: number }).shortfall_probability * 100).toFixed(1)}%</p>
      <p>Holdout Brier score {(result.evaluation as { brier: number }).brier.toFixed(3)}</p>
    </>}
  </section>;
}
