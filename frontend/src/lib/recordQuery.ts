import type { FinancialRecord, RecordKind } from "../services/workspaceApi";

export const dateFields = {
  accounts: "opening_date", transactions: "transaction_date",
  "expected-payments": "due_date", budgets: "due_date",
};
export const sortLabels = {
  newest: "Newest first", oldest: "Oldest first", highest: "Highest amount",
  lowest: "Lowest amount", name: "Name A–Z", added: "Recently added",
};
export type SortOrder = keyof typeof sortLabels;
export type Query = {
  sort: SortOrder;
  search: string;
  from: string;
  until: string;
  filters: Record<string, string>;
};
export function initialQuery(kind: RecordKind): Query {
  return { sort: kind === "budgets" ? "oldest" : "newest", search: "", from: "", until: "", filters: {} };
}

export function recordAmount(r: FinancialRecord) {
  return Number(r.amount ?? r.planned_amount ?? r.balance ?? r.opening_balance ?? 0);
}
export function recordName(r: FinancialRecord) {
  return String(r.name ?? r.source_name ?? r.category ?? "");
}
export function filterValue(record: FinancialRecord, field: string) {
  return field === "transaction_type" && record.is_adjustment ? "adjustment" : record[field];
}

export function selectRecords(records: FinancialRecord[], kind: RecordKind, query: Query) {
  const dateKey = dateFields[kind];
  const term = query.search.trim().toLocaleLowerCase("en-IN");
  const filters = Object.entries(query.filters).filter(([, value]) => value);
  const matching = records.filter(r => {
    const date = String(r[dateKey] ?? "");
    if ((query.from && date < query.from) || (query.until && date > query.until)) return false;
    if (!filters.every(([key, value]) => String(filterValue(r, key)) === value)) return false;
    return !term || [recordName(r), r.description, r.notes, r.category, r.account_name,
      r.source_type, r.priority, r.status, recordAmount(r)]
      .some(value => String(value ?? "").toLocaleLowerCase("en-IN").includes(term));
  });
  return matching.sort((a, b) => {
    const byId = Number(b.id) - Number(a.id);
    const dateOrder = String(b[dateKey] ?? "").localeCompare(String(a[dateKey] ?? "")) || byId;
    switch (query.sort) {
      case "newest": return dateOrder;
      case "oldest": return -dateOrder;
      case "added": return byId;
      case "highest": return recordAmount(b) - recordAmount(a) || dateOrder;
      case "lowest": return recordAmount(a) - recordAmount(b) || dateOrder;
      case "name": return recordName(a).localeCompare(recordName(b), "en-IN") || dateOrder;
    }
  });
}

export function expenseQuery(category: string, period: {period_start: string; period_end: string}): Query {
  return { ...initialQuery("transactions"), from: period.period_start, until: period.period_end,
    filters: { transaction_type: "outflow", category } };
}

export function customerQuery(name: string, status: "pending" | "received"): Query {
  return { ...initialQuery("expected-payments"), sort: "oldest", filters: { status, source_name: name } };
}
