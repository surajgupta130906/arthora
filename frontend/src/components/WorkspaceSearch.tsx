import { Skeleton } from "./MotionControls";
import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import { ArrowUpRight, ChevronRight, Search, X, Users, Wallet, ShieldQuestion, ChartColumn } from "lucide-react";
import { workspaceClient, type FinancialRecord, type RecordKind } from "../services/workspaceApi";
import { initialQuery, selectRecords, recordName, dateFields, recordAmount, type Query } from "../lib/recordQuery";
import { currency, formatDate } from "../lib/format";
import { workspaceNavigation, type WorkspacePage } from "./workspaceNavigation";
import type { InsightView } from "./useSectionNavigation";

type Source = Record<RecordKind, FinancialRecord[]>;
type Props = {
  demo?: Source; token?: string; orgId?: number; revision: number;
  go: (page: WorkspacePage, query?: Query) => void; insight: (view: InsightView) => void;
};
const kinds: RecordKind[] = ["expected-payments", "budgets", "transactions", "accounts"];
const reports = [
  { label: "Payment risk", icon: ShieldQuestion, tags: "delay late prediction shortage" },
  { label: "Budget planner", icon: Wallet, tags: "afford spending reserve delay budget limit" },
  { label: "Customers", icon: Users, tags: "overdue history invoice" },
  { label: "Cash flow", icon: ChartColumn, tags: "spending category expenses analytics" },
] as const;

export default function WorkspaceSearch(props: Props) {
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (!e.repeat && (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen(value => !value);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  return <>
    <button ref={trigger} aria-expanded={open} className="finder-trigger" aria-label="Search workspace" title="Search workspace (Ctrl + K)"
      aria-haspopup="dialog" onClick={() => setOpen(true)}>
      <Search size={17}/><span>Search workspace</span><kbd>Ctrl K</kbd>
    </button>
    {open && <Finder key={props.orgId ?? "demo"} {...props} trigger={trigger} close={() => setOpen(false)}/>}
  </>;
}

function Finder({ go, insight, token, orgId, revision, demo, trigger, close }: Props & { trigger: RefObject<HTMLButtonElement | null>; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [term, setTerm] = useState("");
  const [data, setData] = useState<{ rows: Source; revision: number }>();
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  useLayoutEffect(() => {
    const node = dialog.current!;
    const source = trigger.current?.getBoundingClientRect();
    node.showModal();
    node.querySelector("input")?.focus({ preventScroll: true });
    // Expand the search surface from its launcher without stretching type.
    if (source && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const target = node.getBoundingClientRect();
      const x = source.left - target.left;
      const y = source.top - target.top;
      node.animate([
        {transform:`translate(${x}px, ${y}px)`, clipPath:`inset(0 ${Math.max(0,target.width-source.width)}px ${Math.max(0,target.height-source.height)}px 0 round 12px)`, opacity:.65},
        {transform:"none", clipPath:"inset(0 0 0 0 round 17px)", opacity:1},
      ], {duration:250, easing:"cubic-bezier(.16,.84,.24,1)"});
    }
    return () => node.close();
  }, [trigger]);
  // Load only while searching. Closing the dialog discards private results.
  const query = term.trim().toLocaleLowerCase("en-IN");
  const needsData = !!query && !!orgId && data?.revision !== revision;
  useEffect(() => {
    if (!needsData || !token) return;
    const controller = new AbortController();
    const api = workspaceClient(token);
    Promise.all(kinds.map(async kind => [kind, (await api.get<FinancialRecord[]>(
      "/workspaces/" + orgId + "/" + kind, {signal: controller.signal})).data] as const))
      .then(results => {
        if (controller.signal.aborted) return;
        const rows = Object.fromEntries(results) as Source;
        const names = new Map(rows.accounts.map(a => [a.id, a.name]));
        rows.transactions = rows.transactions.map(t => ({ ...t, account_name: names.get(t.account_id) ?? null }));
        setData({ rows, revision });
      }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [needsData, token, orgId, revision, retry]);
  const records = demo ?? (data?.revision === revision ? data.rows : undefined);
  const shortcuts = [
    ...reports.map(r => ({...r, run: () => insight(r.label)})),
    ...workspaceNavigation.map(r => ({...r, tags: r.id === "Decision Lab" ? "what if simulate" : r.id === "Reports" ? "accounting csv ledger statement reconciliation outstanding export aging zoho import history mapping" : r.id,
      run: () => go(r.id)})),
  ].filter(item => (item.label + " " + item.tags).toLowerCase().includes(query));
  const matches = query && records ? kinds.map(kind => {
    const preset = {...initialQuery(kind), search: term.trim()};
    const list = selectRecords(records[kind], kind, preset);
    return { kind, preset, list, section: workspaceNavigation.find(l => l.id === kind)! };
  }).filter(group => group.list.length) : [];
  function pick(run: () => void) {
    dialog.current?.close();
    close();
    run();
  }
  return <dialog className="finder" aria-label="Find records and pages" ref={dialog}
    onCancel={close} onClick={e => { if (e.target === dialog.current) close(); }}
    onKeyDown={e => {
      if (e.key === "Escape") {
        e.preventDefault();
        close();
        return;
      }
      const buttons = Array.from(dialog.current!.querySelectorAll<HTMLButtonElement>(".finder-list button"));
      const index = buttons.indexOf(e.target as HTMLButtonElement);
      if (e.key === "Enter" && e.target instanceof HTMLInputElement) {
        e.preventDefault(); buttons[0]?.click();
      }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const next = index + (e.key === "ArrowDown" ? 1 : -1);
        if (buttons[next]) buttons[next].focus();
        else dialog.current?.querySelector("input")?.focus();
      }
    }}>
    <div className="finder-input"><Search size={20}/>
      <input aria-label="Search records and pages" type="search" value={term} onChange={e => setTerm(e.target.value)}
        placeholder="Search customers, bills, amounts or pages…" autoComplete="off"/>
      <button aria-label="Close search" onClick={close}><X size={20}/></button>
    </div>
    <div className="finder-list" key={query}>
      {needsData && (error ? <p role="alert">Couldn’t load records. <button onClick={() => {setError(false); setRetry(n => n + 1);}}>Retry</button></p>
        : <Skeleton kind="search" label="Searching your records…"/>)}
      {matches.map(({kind, section, list, preset}) => <section key={kind}>
        <h3>{section.label} · {list.length}</h3>
        {list.slice(0, 4).map(r => <button key={String(r.id)} onClick={() => pick(() =>
          go(kind, {...initialQuery(kind), filters: { id: String(r.id) }}))}>
          <section.icon size={18}/><span>{recordName(r)}<small>#{r.id} {r[dateFields[kind]] && " · " + formatDate(String(r[dateFields[kind]]))} {r.status && " · " + r.status}</small></span>
          <strong>{currency(recordAmount(r))}</strong><ChevronRight size={15}/>
        </button>)}
        {list.length > 4 && <button onClick={() => pick(() => go(kind, preset))}>See all {list.length} results <ArrowUpRight size={16}/></button>}
      </section>)}
      {!!shortcuts.length && <section><h3>Go to</h3>
        {shortcuts.map(({label, icon: Icon, run}) => <button key={label} onClick={() => pick(run)}>
          <Icon size={18}/><span>{label}</span><ArrowUpRight size={15}/>
        </button>)}</section>}
      {!needsData && !shortcuts.length && !matches.length && <p role="status">Nothing found. Try part of a name or an amount.</p>}
    </div>
  </dialog>;
}
