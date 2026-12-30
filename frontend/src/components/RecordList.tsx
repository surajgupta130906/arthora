import { PillGroup } from "./MotionControls";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowDownLeft, ArrowUpRight, ArrowUpDown, ChevronLeft, ChevronRight, Landmark,
  CalendarDays, ReceiptText, Search, SlidersHorizontal } from "lucide-react";
import { currency, formatDate } from "../lib/format";
import { groupBills, filterValue, dateFields, initialQuery, recordAmount, recordName, selectRecords, sortLabels,
  type Query, type SortOrder } from "../lib/recordQuery";
import type { FinancialRecord, RecordKind } from "../services/workspaceApi";

const config = {
  accounts: { date: "Opening date", search: "Find an account", fields: ["account_type", "is_active"] },
  transactions: { date: "Transaction date", search: "Search notes, categories or accounts", fields: ["transaction_type", "category", "account_id"] },
  "expected-payments": { date: "Due date", search: "Search customers or invoice notes", fields: ["status", "source_type", "source_name"] },
  budgets: { date: "Due date", search: "Search bills or categories", fields: ["status", "category", "priority", "is_recurring"] },
};
const labels: Record<string, string> = {
  status: "All statuses", transaction_type: "All movements", category: "All categories",
  account_type: "All types", is_active: "All statuses", account_id: "All accounts",
  source_type: "All sources", source_name: "All customers", priority: "All priorities", is_recurring: "All schedules",
};
const pageSize = 15;

function display(field: string, value: string) {
  if (field === "is_recurring") return value === "true" ? "Recurring" : "One-time";
  if (field === "is_active") return value === "true" ? "Active" : "Inactive";
  if (field === "transaction_type" && value === "adjustment") return "Balance adjustments";
  if (field === "transaction_type") return value === "inflow" ? "Money received" : "Money spent";
  return value.charAt(0).toUpperCase() + value.slice(1);
}

type ListView = { query: Query; page: number; expanded: boolean };

export default function RecordList({ records, kind, actions, preset }: {
  preset?: Query;
  records: FinancialRecord[];
  kind: RecordKind;
  actions?: (record: FinancialRecord) => ReactNode;
}) {
  // A drill-down receives a distinct query object. Keep previous searches
  // and pages available when Back restores its original preset.
  const [lists, setLists] = useState(() => new Map<Query | undefined, ListView>());
  const view = lists.get(preset) ?? { query: preset ?? initialQuery(kind), page: 0, expanded: Boolean(preset && !preset.filters.id) };
  const { query, page, expanded } = view;
  function change(patch: Partial<ListView>) {
    const next = new Map(lists);
    next.delete(preset);
    next.set(preset, { ...view, ...patch });
    if (next.size > 51) next.delete(next.keys().next().value);
    setLists(next);
  }
  const summary = useRef<HTMLDivElement>(null);
  const seen = useRef(new WeakSet<Query>());
  useEffect(() => {
    if (!preset || seen.current.has(preset)) return;
    seen.current.add(preset);
    const ledger = summary.current?.closest(".ledger");
    if (ledger && ledger.getBoundingClientRect().top > window.innerHeight / 2) {
      ledger.scrollIntoView({block: "start"});
    }
  }, [preset]);
  function goToPage(number: number) {
    change({ page: number });
    summary.current?.focus({preventScroll: true});
    summary.current?.scrollIntoView({block: "start"});
  }
  const update = (patch: Partial<Query>) => change({ query: { ...query, ...patch }, page: 0 });
  const dateKey = dateFields[kind];
  const hasDate = records.some(r => r[dateKey]);
  const settings = config[kind];
  const invalid = Boolean(query.from && query.until && query.from > query.until);
  const [selectedIds, setSelectedIds] = useState<Record<string, string>>({});
  const filtered = selectRecords(records, kind, query);
  const list = groupBills(filtered, kind === "budgets");
  const pages = Math.ceil(list.length / pageSize);
  const current = Math.min(page, Math.max(0, pages - 1));
  const offset = current * pageSize;
  const filterCount = Object.values(query.filters).filter(Boolean).length + Number(Boolean(query.from || query.until));
  const changed = filterCount || query.search || query.sort !== initialQuery(kind).sort;
  const fields = settings.fields.filter(field => query.filters[field] || records.some(r => r[field] != null));

  const quick = kind === "transactions" ? "transaction_type" : kind === "accounts" ? "is_active" : "status";
  const options = [...new Set(records.map(r => filterValue(r, quick)).filter(v => v != null).map(String))];
  const choices = ["", ...options];
  const setQuick = (value: string) => update({filters: {...query.filters, [quick]: value}});
  function selectField(field: string) {
    const options = new Map<string, string>();
    for (const r of records) {
      if (r[field] == null) continue;
      const value = String(filterValue(r, field));
      options.set(value, field === "account_id" ? String(r.account_name ?? value) : display(field, value));
    }
    const selected = query.filters[field] ?? "";
    if (selected && !options.has(selected)) options.set(selected, display(field, selected));
    return <select key={field} aria-label={labels[field]} value={selected}
      onChange={e => update({ filters: { ...query.filters, [field]: e.target.value } })}>
      <option value="">{labels[field]}</option>
      {[...options].sort((a, b) => a[1].localeCompare(b[1])).map(([id, label]) =>
        <option key={id} value={id}>{label}</option>)}
    </select>;
  }

  return <section className="panel ledger">
    {options.length > 1 && !query.filters.id && <PillGroup className="ledger-quick" label="Quick filters">
      {choices.map(value => <button key={value} aria-pressed={(query.filters[quick] || "") === value}
        onClick={() => setQuick(value)}>{value ? display(quick, value) : labels[quick]}</button>)}
    </PillGroup>}
    <div className="ledger-toolbar">
      <label className="ledger-control ledger-search"><Search size={17}/>
        <input type="search" aria-label={settings.search} placeholder={settings.search} value={query.search}
          onChange={e => update({ search: e.target.value, filters: { ...query.filters, id: "" } })}/></label>
      <label className="ledger-control"><ArrowUpDown size={16}/>
        <select aria-label="Sort records" value={query.sort} onChange={e => update({ sort: e.target.value as SortOrder })}>
          {Object.entries(sortLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <button className="ledger-toggle" aria-expanded={expanded} onClick={() => change({ expanded: !expanded })}>
        <SlidersHorizontal size={16}/> Filters {filterCount > 0 && <b>{filterCount}</b>}
      </button>
    </div>
    {expanded && <div className="ledger-filters">
      {fields.map(selectField)}
      {hasDate && <>{(["from", "until"] as const).map(field => <label key={field}>
        {field === "from" ? "From" : "To"}
        <input type="date" value={query[field]} onChange={e => update({ [field]: e.target.value })}/>
      </label>)}</>}
    </div>}
    <div className="ledger-summary" ref={summary} tabIndex={-1}>
      {query.filters.id && <button className="ws-chip" onClick={() => update({ filters: {...query.filters, id: ""} })}>
        Record #{query.filters.id} ×</button>}
      <span role="status">{list.length ? `${offset+1}–${Math.min(offset+pageSize, list.length)} of ${list.length}` : "0 results"}
        {list.length < filtered.length && " · Similar bills grouped by due date"}
        {filtered.length !== records.length && ` · ${records.length} records total`}
        {hasDate && ` · ${settings.date}`}</span>
      {Boolean(changed) && <button className="ws-link" onClick={() => update(initialQuery(kind))}>Reset</button>}
    </div>
    {invalid ? <p role="alert">Choose an end date on or after the start date.</p> :
      !list.length ? <p className="ledger-empty">No matching records. Try a different search or reset the filters.</p> :
      list.slice(offset, offset + pageSize).map(group => {
        const key = String(group[0].id);
        const r = group.find(item => String(item.id) === selectedIds[key]) ?? group[0];
        const movement = String(r.transaction_type ?? "");
        const Icon = kind === "accounts" ? Landmark : kind === "budgets" ? CalendarDays :
          kind === "expected-payments" ? ReceiptText : movement === "inflow" ? ArrowDownLeft : ArrowUpRight;
        const details = kind === "accounts" ? [r.account_type ?? r.type, r.opening_balance != null ? "Opening balance " + currency(Number(r.opening_balance)) : null] :
          kind === "transactions" ? [r.account_name, r.description] :
          kind === "budgets" ? ["#" + r.id, r.category, r.priority, r.is_recurring ? "Recurring" : "One-time"] :
          [r.source_type, r.notes, r.received_date ? `Received ${formatDate(String(r.received_date))}` :
            r.status === "pending" && r.expected_date ? `Expected ${formatDate(String(r.expected_date))}` : null];
        const status = String(r.status ?? (r.is_active == null ? "" : r.is_active ? "active" : "inactive"));
        const partial = Number(r.settled_amount) > 0 && Number(r.remaining_amount) > 0;
        const controls = actions?.(r);
        return <article className="ledger-row" key={String(r.id)}>
          <span className={`ledger-icon ${movement}`}><Icon size={18}/></span>
          <div className="ledger-info"><strong>{recordName(r)}</strong>
            <small>{details.filter(Boolean).join(" · ")}</small>
            {group.length > 1 && <div className="bill-copies">
              <label>{group.length} matching bills · Review by ID
                <select value={String(r.id)} onChange={e => setSelectedIds({...selectedIds, [key]: e.target.value})}>
                  {group.map(b => <option key={String(b.id)} value={String(b.id)}>#{String(b.id)} · {String(b.priority)} · {b.is_recurring ? "Monthly" : "One-time"}</option>)}
                </select>
              </label>
              <small>Each saved bill still counts separately. Actions apply to #{String(r.id)} only.</small>
            </div>}
            {r.status === "voided" && <small>{currency(Number(r.settled_amount))} reversed</small>}
            {kind === "budgets" && status === "paid" && Number(r.settled_amount) > recordAmount(r) &&
              <small>{currency(Number(r.settled_amount))} paid · {currency(Number(r.settled_amount) - recordAmount(r))} over budget</small>}
            {partial && <small>{currency(Number(r.settled_amount))} of {currency(recordAmount(r))} settled</small>}
          </div>
          {status && <span className={`ledger-tag ${status}`}>{display("status", status)}</span>}
          <div className="ledger-money">
            {kind === "accounts" && <small>Current balance</small>}
            <strong className={movement === "inflow" ? "positive" : ""}>
            {movement ? movement === "inflow" ? "+" : "−" : ""}{partial ? currency(Number(r.remaining_amount)) + " left" : currency(recordAmount(r))}</strong>
            {r[dateKey] && <small>{dateKey === "due_date" ? "Due " : dateKey === "opening_date" ? "Opened " : ""}{formatDate(String(r[dateKey]))}</small>}
          </div>
          {controls && <div className="ledger-actions">{controls}</div>}
        </article>;
      })}
    {pages > 1 && <div className="ledger-pager">
      <button disabled={!current} aria-label="Previous page" onClick={() => goToPage(current - 1)}><ChevronLeft size={17}/></button>
      <span>Page {current + 1} of {pages}</span>
      <button disabled={current + 1 >= pages} aria-label="Next page" onClick={() => goToPage(current + 1)}><ChevronRight size={17}/></button>
    </div>}
  </section>;
}
