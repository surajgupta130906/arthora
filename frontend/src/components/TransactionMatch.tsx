import { useEffect, useState, type FormEvent } from "react";
import axios from "axios";
import { groupBills, partialSearch } from "../lib/recordQuery";
import { currency, formatDate } from "../lib/format";
import { workspaceClient, type FinancialRecord } from "../services/workspaceApi";

type Source = {
  id: number; name: string; category: string | null; due_date: string; total: number;
  prior: number; status: string;
};
type Choice = Source & {
  remaining: number; over_budget: number; historical: boolean; partial: boolean; snapshot: string;
};
type Matches = {
  transaction: { amount: string; date: string; type: string; account_id: number; category: string; description: string | null };
  choices: Choice[];
  unavailable: (Source & { reason: string; outstanding: number })[];
};

function failure(error: unknown) {
  const detail = axios.isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === "string" ? detail : "Couldn’t load or save this match. Refresh the list and try again.";
}

export default function TransactionMatch({ token, orgId, row, revision, cancel, done }: {
  token: string; orgId: number; revision: number; row: FinancialRecord; cancel: () => void; done: (message: string) => void;
}) {
  const path = "/workspaces/" + orgId + "/transactions/" + row.id;
  const [loaded, setLoaded] = useState<{revision: number; data?: Matches; error?: string}>();
  const report = loaded?.revision === revision ? loaded.data : undefined;
  const loadError = loaded?.revision === revision ? loaded.error : undefined;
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
          setLoaded({revision, error: "The transaction was edited. Reopen it from the latest transaction list."});
        } else {
          setLoaded({revision, data});
          setSelected(previous => data.choices.find(c => c.snapshot === previous?.snapshot));
          setStale(false); setError("");
        }
      }).catch(e => { if (!controller.signal.aborted) setLoaded({revision, error: failure(e)}); });
    return () => controller.abort();
  }, [token, path, row, attempt, revision]);

  function refresh() {
    setLoaded(undefined); setSelected(undefined); setError(""); setStale(false);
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
      const status = data.over_budget > 0 ? "Paid in full. " + currency(data.over_budget) + " over budget."
        : data.remaining ? currency(data.remaining) + " still due." : receipt ? "Received in full." : "Paid in full.";
      done("Matched to " + data.name + ". " + status + " Account balance unchanged.");
    } catch (e) {
      setError(failure(e));
      if (axios.isAxiosError(e) && [404,409].includes(e.response?.status ?? 0)) setStale(true);
    } finally { setSaving(false); }
  }

  const matches = (c: Source) => partialSearch(search,
    [c.name, c.category, c.status, c.total, c.total - c.prior], c.id, c.due_date);
  const visible = groupBills(report?.choices.filter(matches) ?? [], !receipt);
  const blocked = groupBills(report?.unavailable.filter(matches) ?? [], !receipt);
  function matchLabel(c: Choice) {
    if (c.over_budget > 0) return currency(c.over_budget) + " over budget";
    return c.historical ? "Historical · already completed" : c.partial ? "Partial payment" : "Exact match";
  }
  function choose(c?: Choice) {
    setSelected(c); setError("");
  }
  return <section className="panel ws-card op-form match-panel">
    <div className="plan-head">
      <h2>Match {receipt ? "income to a customer payment" : "expense to a bill"}</h2>
      <button className="ws-link" disabled={saving} onClick={refresh}>Refresh matches</button>
    </div>
    <div><strong>{currency(Number(row.amount))} · {String(row.description || row.category)}</strong>
      <p className="ws-help">{String(row.account_name || "")} · {String(row.category)} · {formatDate(String(row.transaction_date))}</p>
    </div>
    <p className="ws-help">This transaction has already changed your balance. Matching links the full amount to one {noun} without moving cash again.</p>
    {loadError && <p role="alert" className="ws-alert">{loadError}</p>}
    {!report && !loadError && <p role="status">Looking for eligible records…</p>}
    <form className="op-inline" onSubmit={confirm}>
      {report && <>
        <label>Find a {noun}
          <input type="search" value={search} disabled={saving || stale} placeholder={receipt ? "Customer, amount, date or #ID" : "Bill, category, amount, date or #ID"}
            onChange={e => { setSearch(e.target.value); choose(); }}/>
        </label>
        {visible.length > 0 ? <fieldset className="match-list" disabled={saving || stale}>
          <legend>Select one {noun}</legend>
          {visible.map(group => {
            const c = group[0];
            if (group.length > 1) return <div className="bill-copies" key={c.id}>
              <label>{c.name} · {c.category} · Due {formatDate(c.due_date)} · {currency(c.total - c.prior)} · {matchLabel(c)}
                <select value={group.find(item => item.id === selected?.id)?.id ?? ""}
                  onChange={e => choose(group.find(item => String(item.id) === e.target.value))}>
                  <option value="">Choose one of {group.length} matching bill IDs</option>
                  {group.map(item => <option key={item.id} value={item.id}>Bill #{item.id}</option>)}
                </select>
              </label>
            </div>;
            return <label key={c.id} className="match-choice">
              <input type="radio" name="source_id" value={c.id} checked={selected?.id === c.id}
                onChange={() => choose(c)}/>
              <span><strong>{c.name}</strong>
                <small>#{c.id} · {c.category && c.category + " · "}Due {formatDate(c.due_date)}</small>
                <small>{matchLabel(c)}</small></span>
              <strong>{currency(c.total - c.prior)}{!c.historical && " due"}</strong>
            </label>;
          })}
        </fieldset> : <div role="status" className="match-preview">
          <strong>No eligible {noun} found</strong>
          {search.trim() && !blocked.length ? <p>Try part of the name, an amount or the due date.</p> :
            <p>Choose an open {noun} with at least {currency(report.transaction.amount)} outstanding, or an unlinked historical record for this exact amount.
              {!receipt && " A larger expense can match a monthly budget in the same category and month, through its due date."}</p>}
          {search && <button type="button" className="ws-link" onClick={() => setSearch("")}>Clear search</button>}
        </div>}
        {blocked.length > 0 && <details className="plan-details" open={!visible.length}>
          <summary>Why other records can’t be matched ({blocked.length})</summary>
          <div className="match-list">{blocked.map(group => {
            const c = group[0];
            return <div className="match-preview" key={c.id}>
              <strong>{c.name} · {group.map(b => "#" + b.id).join(", ")}</strong>
              <p>Due {formatDate(c.due_date)} · {currency(c.total)} total · {currency(c.outstanding)} outstanding</p>
              <p>{c.reason}</p>
            </div>;
          })}</div>
        </details>}
        {visible.length > 0 && <>
        {selected && <div className="match-preview" aria-live="polite">
          <strong>{selected.name} · #{selected.id} · {currency(selected.total)} total</strong>
          {selected.over_budget > 0 ? <p>
            {currency(selected.prior)} previously paid + {currency(report.transaction.amount)} from this expense.{" "}
            <strong>{currency(selected.over_budget)} over budget.</strong>{" "}
            This month will be marked paid with {currency(0)} due. The planned amount and future months stay unchanged.
          </p> : selected.historical ? <p>This completed record will be linked to the existing transaction.</p> :
            <p>{currency(selected.prior)} previously settled + {currency(report.transaction.amount)} from this transaction.{" "}
              {selected.partial ? currency(selected.remaining) + " will remain due." :
                receipt ? "This payment will be marked received." : "This bill will be marked paid."}</p>}
          {!selected.over_budget && selected.category && selected.category !== row.category && <p>Spending stays under {String(row.category)}. The bill belongs to {selected.category}.</p>}
        </div>}
        <label>Note (optional)<input name="reason" value={reason} maxLength={300} disabled={saving || stale}
          onChange={e => setReason(e.target.value)} placeholder="Invoice number or reference"/></label>
        </>}
      </>}
      {error && <p role="alert" className="ws-alert">{error}</p>}
      <div className="ws-actions">
        {visible.length > 0 && !stale && <button type="submit" className="ws-primary" disabled={saving}>
          {saving ? "Matching…" : "Confirm match"}</button>}
        <button type="button" className="ws-secondary" disabled={saving} onClick={cancel}>Cancel</button>
      </div>
    </form>
  </section>;
}
