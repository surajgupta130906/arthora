import { useEffect, useState, type FormEvent } from "react";
import axios from "axios";
import { currency, formatDate } from "../lib/format";
import { workspaceClient, type FinancialRecord } from "../services/workspaceApi";

type Choice = {
  id: number; name: string; category: string | null; due_date: string; total: number;
  prior: number; remaining: number; historical: boolean; partial: boolean; snapshot: string;
};
type Matches = {
  transaction: { amount: string; date: string; type: string; account_id: number; category: string; description: string | null };
  choices: Choice[];
};

function failure(error: unknown) {
  const detail = axios.isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === "string" ? detail : "Couldn’t load or save this match. Refresh the list and try again.";
}

export default function TransactionMatch({ token, orgId, row, cancel, done }: {
  token: string; orgId: number; row: FinancialRecord; cancel: () => void; done: (message: string) => void;
}) {
  const path = "/workspaces/" + orgId + "/transactions/" + row.id;
  const [report, setReport] = useState<Matches>();
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<Choice>();
  const [search, setSearch] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [stale, setStale] = useState(false);
  const receipt = row.transaction_type === "inflow";
  const noun = receipt ? "customer payment" : "bill";

  useEffect(() => {
    const controller = new AbortController();
    workspaceClient(token).get<Matches>(path + "/matches", {signal: controller.signal})
      .then(({data}) => {
        if (controller.signal.aborted) return;
        const t = data.transaction;
        if (t.type !== row.transaction_type || t.date !== row.transaction_date || t.account_id !== row.account_id ||
          t.category !== row.category || Number(t.amount) !== Number(row.amount) || t.description !== row.description) {
          setError("The transaction was edited. Reopen it from the latest transaction list.");
        } else setReport(data);
      }).catch(e => { if (!controller.signal.aborted) setError(failure(e)); });
    return () => controller.abort();
  }, [token, path, row, attempt]);

  function refresh() {
    setReport(undefined); setSelected(undefined); setError(""); setSearch(""); setStale(false);
    setAttempt(n => n + 1);
  }

  async function confirm(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (saving || stale || !report) return;
    if (!selected) { setError("Select a " + noun + " above to confirm the match."); return; }
    setSaving(true); setError("");
    try {
      const {data} = await workspaceClient(token).post(path + "/match", {
        kind: receipt ? "expected-payments" : "budgets", source_id: selected.id,
        confirmed_amount: report.transaction.amount, snapshot: selected.snapshot, reason: reason.trim(),
      });
      const status = data.remaining ? currency(data.remaining) + " still due." : receipt ? "Received in full." : "Paid in full.";
      done("Matched to " + data.name + ". " + status + " Account balance unchanged.");
    } catch (e) {
      setError(failure(e));
      if (axios.isAxiosError(e) && [404,409].includes(e.response?.status ?? 0)) setStale(true);
    } finally { setSaving(false); }
  }

  const query = search.trim().toLocaleLowerCase("en-IN");
  const visible = report?.choices.filter(c =>
    [c.name, c.category, c.due_date, c.id].some(value => String(value ?? "").toLocaleLowerCase("en-IN").includes(query)));
  return <section className="panel ws-card op-form match-panel">
    <div className="plan-head">
      <h2>Match {receipt ? "income to a customer payment" : "expense to a bill"}</h2>
      <button className="ws-link" disabled={saving} onClick={refresh}>Refresh matches</button>
    </div>
    <div><strong>{currency(Number(row.amount))} · {String(row.description || row.category)}</strong>
      <p className="ws-help">{String(row.account_name || "")} · {String(row.category)} · {formatDate(String(row.transaction_date))}</p>
    </div>
    <p className="ws-help">This transaction has already changed your balance. Matching links the full amount to one {noun} without moving cash again.</p>
    {!report && !error && <p role="status">Looking for eligible records…</p>}
    {report?.choices.length === 0 && <div role="status" className="match-preview">
      <strong>No eligible {noun} found</strong>
      <p>Check {receipt ? "Customer payments" : "Budgets & bills"} for an open {noun} with at least {currency(report.transaction.amount)} outstanding.
        {receipt && " The transaction cannot predate the invoice."} It must be on or after any earlier instalment.</p>
      <p>Completed records must be unlinked and match the exact amount{receipt ? " and receipt date" : ""}. Already linked entries are excluded to prevent duplicates.</p>
    </div>}
    <form className="op-inline" onSubmit={confirm}>
      {!!report?.choices.length && <>
        <label>Find a {noun}
          <input type="search" value={search} disabled={saving || stale} placeholder={receipt ? "Customer or due date" : "Bill, category or due date"}
            onChange={e => { setSearch(e.target.value); setSelected(undefined); setError(""); }}/>
        </label>
        <fieldset className="match-list" disabled={saving || stale}>
          <legend>Select one {noun}</legend>
          {!visible?.length && <p role="status">No results. Try a different search.</p>}
          {visible?.map(c => <label key={c.id} className="match-choice">
            <input type="radio" name="source_id" value={c.id} checked={selected?.id === c.id}
              onChange={() => { setSelected(c); setError(""); }}/>
            <span><strong>{c.name}</strong>
              <small>#{c.id} · {c.category && c.category + " · "}Due {formatDate(c.due_date)}</small>
              <small>{c.historical ? "Historical · already completed" : c.partial ? "Partial payment" : "Exact match"}</small></span>
            <strong>{currency(c.total - c.prior)}{!c.historical && " due"}</strong>
          </label>)}
        </fieldset>
        {selected && <div className="match-preview" aria-live="polite">
          <strong>{selected.name} · {currency(selected.total)} total</strong>
          {selected.historical ? <p>This completed record will be linked to the existing transaction.</p> :
            <p>{currency(selected.prior)} previously settled + {currency(report.transaction.amount)} from this transaction.{" "}
              {selected.partial ? currency(selected.remaining) + " will remain due." :
                receipt ? "This payment will be marked received." : "This bill will be marked paid."}</p>}
          {selected.category && selected.category !== row.category && <p>Spending stays under {String(row.category)}. The bill belongs to {selected.category}.</p>}
        </div>}
        <label>Note (optional)<input name="reason" value={reason} maxLength={300} disabled={saving || stale}
          onChange={e => setReason(e.target.value)} placeholder="Invoice number or reference"/></label>
      </>}
      {error && <p role="alert" className="ws-alert">{error}</p>}
      <div className="ws-actions">
        {!!report?.choices.length && !stale && <button type="submit" className="ws-primary" disabled={saving}>
          {saving ? "Matching…" : "Confirm match"}</button>}
        <button type="button" className="ws-secondary" disabled={saving} onClick={cancel}>Cancel</button>
      </div>
    </form>
  </section>;
}
