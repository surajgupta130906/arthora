import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import { budgetCsv, budgetLabel, filterBudget } from "../lib/budgetReport";
import { currency } from "../lib/format";
import type { MonthlyBudget } from "../types/finance";
import "./Planning.css";

function download(report: MonthlyBudget) {
  const url = URL.createObjectURL(new Blob([budgetCsv(report)], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.download = "Arthora-budget-" + report.month + ".csv";
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function BudgetReview({ token = "", orgId, revision = 0 }: {
  token?: string; orgId?: number; revision?: number;
}) {
  const [month, setMonth] = useState(() => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Kolkata" }).slice(0, 7));
  const [attempt, setAttempt] = useState(0);
  const [review, setReview] = useState<{ key: string; data?: MonthlyBudget }>();
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const [sort, setSort] = useState("variance");
  function clear() { setTerm(""); setStatus(""); setSort("variance"); }
  const path = (orgId ? `/workspaces/${orgId}` : "/demo") + "/budget-variance";
  const key = [path, month, revision, attempt].join("/");
  const ready = review?.key === key;
  const full = ready ? review.data : undefined;
  const report = full && filterBudget(full, term, status, sort);
  useEffect(() => {
    if (!month) return;
    const controller = new AbortController();
    workspaceClient(token).get<MonthlyBudget>(path, { params: { month }, signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setReview({ key, data }); })
      .catch(() => { if (!controller.signal.aborted) setReview({ key }); });
    return () => controller.abort();
  }, [key, month, path, token]);
  const flagged = full?.categories.filter(row => Number(row.variance) < 0) ?? [];
  return <section className="panel ws-card budget-review" aria-label="Monthly budget review">
    <div className="plan-head">
      <div><h2>Budget vs actual</h2><p className="ws-help">Compare bills due with money spent in the selected month.</p></div>
      <div className="ws-actions">
        <input aria-label="Budget month" type="month" value={month} min="1000-01" max="9999-12"
          onChange={e => { setMonth(e.target.value); clear(); }} />
        <button className="ws-secondary" disabled={!report?.categories.length}
          onClick={() => report && download(report)}><Download size={16}/>{term || status ? "Export filtered CSV" : "Export CSV"}</button>
      </div>
    </div>
    {!month ? <p>Choose a month to review.</p> : !ready ? <p role="status">Loading monthly totals…</p> :
      !report ? <p role="alert">Could not load this month. <button className="ws-link" onClick={() => setAttempt(n => n + 1)}>Retry</button></p> :
      !full?.categories.length ? <p className="ws-help">No bills due or expenses recorded in this month.</p> : <>
        <div className="report-filters">
          <label>Category search<input type="search" value={term} placeholder="All categories" onChange={e => setTerm(e.target.value)}/></label>
          <label>Budget status<select value={status} onChange={e => setStatus(e.target.value)}>
            <option value="">All statuses</option><option value="Alerts">Overruns and unbudgeted</option>
            {["Over budget","Below budget","On budget","Unbudgeted","Unpaid"].map(label => <option key={label}>{label}</option>)}
          </select></label>
          <label>Sort categories<select value={sort} onChange={e => setSort(e.target.value)}>
            <option value="variance">Largest overrun</option><option value="spent">Highest spending</option>
            <option value="unpaid">Highest unpaid</option><option value="name">Name A–Z</option>
          </select></label>
        </div>
        <div className="plan-head"><p className="ws-help" role="status">{report.categories.length} of {full.categories.length} categories · Totals reflect these filters</p>
          <button className="ws-link" onClick={clear}>Clear report filters</button></div>
        <div className="ws-metrics">
          <div className="ws-metric"><small>Budgeted</small><strong>{currency(report.budget)}</strong></div>
          <div className="ws-metric"><small>Spent</small><strong>{currency(report.spent)}</strong></div>
          <div className="ws-metric"><small>{Number(report.variance) < 0 ? "Over budget" : "Budget minus spent"}</small>
            <strong className={Number(report.variance) < 0 ? "negative" : ""}>{currency(Math.abs(Number(report.variance)))}</strong></div>
          <div className="ws-metric"><small>Unpaid bills</small><strong>{currency(report.outstanding)}</strong></div>
        </div>
        <details className="plan-details">
          <summary>Category breakdown · Full month · {flagged.length ? <span className="negative">{flagged.length} over budget or unbudgeted</span> : "Within budget"}</summary>
          {flagged.length > 0 && <button className="ws-chip" aria-pressed={status === "Alerts"} onClick={() => setStatus(status === "Alerts" ? "" : "Alerts")}>
            {status === "Alerts" ? "Clear overrun filter" : "Only show overruns"}</button>}
          {report.categories.map(row => {
            const percent = Number(row.budget) ? Number(row.spent) / Number(row.budget) * 100 : 100;
            return <div className="budget-line" key={row.category}>
              <div className="plan-head"><strong>{row.category}</strong>
                <span className={Number(row.variance) < 0 ? "negative" : ""}>{budgetLabel(row)}
                  {Number(row.variance) !== 0 && " · " + currency(Math.abs(Number(row.variance)))}
                  {Number(row.budget) > 0 && Number(row.variance) !== 0 && ` (${Math.abs(percent - 100).toLocaleString("en-IN", {maximumFractionDigits: 2})}%)`}</span></div>
              <div className="budget-track" aria-hidden="true"><div style={{ width: Math.min(100, percent) + "%",
                background: Number(row.variance) < 0 ? "var(--red)" : "var(--accent-text)" }}/></div>
              <small>{currency(row.spent)} spent · {currency(row.budget)} budgeted · {currency(row.outstanding)} unpaid</small>
            </div>;
          })}
        </details>
        <p className="ws-help">Budget uses bill due dates. Spending uses actual payment dates, including manual entries. A payment in another month can create a difference. Unpaid bills are shown separately.</p>
      </>}
  </section>;
}
