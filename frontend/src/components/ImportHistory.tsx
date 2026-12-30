import { useState } from "react";
import { History, ChevronDown } from "lucide-react";
import { useReport } from "../lib/useReport";
import { money } from "../lib/accounting";
import { formatDate } from "../lib/format";
import { initialQuery, type Query } from "../lib/recordQuery";
import type { WorkspacePage } from "./workspaceNavigation";

type Receipt = {
  id:number; account_id:number; account:string|null; source:string; layout:string;
  who:string; when:string; created:number; matched:number; skipped:number;
  corrected:number; excluded:{line:number;reason:"reference"|"changed"|"unavailable"}[];
  change:string|null; after:string|null; checked:boolean;
};
type Snapshot = { account_id:number; date:string; amount:string };
type Movement = { id:number; action:string; current:Snapshot|null; original:Snapshot|null;
  state:"changed"|"unchanged"|"unavailable"|"current" };

const reasons={reference:"reference already recorded",changed:"ledger differs",unavailable:"entry unavailable"};
const defaults={search:"",source:"all",order:"newest"};

function describe(value:Snapshot) {
  return money(value.amount)+" · "+formatDate(value.date)+" · Account #"+value.account_id;
}

export default function ImportHistory({token,orgId,active,revision,go}:{
  token:string; orgId:number; active:boolean; revision:number;
  go:(page:WorkspacePage,query?:Query)=>void;
}) {
  const base="/workspaces/"+orgId+"/statements/history";
  const [pages,setPages]=useState<number[]>([]);
  const [expanded,open]=useState<number>();
  const [retry,attempt]=useState(1);
  const [filters,setFilters]=useState(defaults);
  const [input,setInput]=useState("");
  const [changesOnly,showChanges]=useState(false);
  const cursor=pages.at(-1);
  const params=new URLSearchParams({source:filters.source,order:filters.order});
  if(filters.search) params.set("q",filters.search);
  if(cursor) params.set("before",String(cursor));
  const list=useReport<{items:Receipt[];before:number|null}>(token,base+"?"+params,revision,active?retry:0);
  const detail=useReport<Movement[]>(token,base+"/"+expanded,revision,active&&expanded?retry:0);
  const error=<p role="alert">Couldn’t load import history. <button className="ws-link" onClick={()=>attempt(n=>n+1)}>Retry</button></p>;
  const next=list?.data?.before;
  function changePage(values:number[]){ open(undefined); setPages(values); showChanges(false); }
  function update(patch:Partial<typeof defaults>){
    changePage([]); setFilters({...filters,search:input.trim(),...patch});
  }
  const changes=detail?.data?.filter(t=>t.state==="changed" || t.state==="unavailable")??[];
  const filtered=!!filters.search || filters.source!=="all";
  return <section className="panel import-history" hidden={!active}>
    <h2><History size={19}/> Import history</h2>
    <p className="ws-help">Confirmed imports only. Open a batch to compare the original amounts with today’s ledger.</p>
    <form className="ws-form mapping-tools history-tools" onSubmit={e=>{e.preventDefault();update({});}}>
      <label>Find an import<input type="search" value={input} maxLength={100}
        placeholder="Account, person or batch #" onChange={e=>setInput(e.target.value)}/></label>
      <label>Import type<select value={filters.source} onChange={e=>update({source:e.target.value})}>
        <option value="all">All sources</option><option value="signed">Signed CSV</option>
        <option value="split">Debit / credit CSV</option><option value="zoho">Zoho Books</option>
      </select></label>
      <label>Sort imports<select value={filters.order} onChange={e=>update({order:e.target.value})}>
        <option value="newest">Newest first</option><option value="oldest">Oldest first</option>
      </select></label>
      <button type="submit" className="ws-secondary">Search imports</button>
      {(input || filtered || filters.order!=="newest") && <button type="button" className="ws-link"
        onClick={()=>{setInput("");update(defaults);}}>Clear filters</button>}
    </form>
    {filters.search && <p className="ws-help">Results for “{filters.search}”</p>}
    {!list ? <p role="status">Loading imports…</p> : !list.data ? error : <>
      {!list.data.items.length && <p role="status">{filtered?"No imports match these filters.":"No confirmed statements yet."}</p>}
      {list.data.items.map(r=><div key={r.id}>
        <button className="report-row" aria-expanded={expanded===r.id} onClick={()=>{showChanges(false);open(expanded===r.id?undefined:r.id);}}>
          <span><b>{r.account||"Account"} #{r.account_id}</b> · {r.source==="zoho"?"Zoho Books":r.layout==="signed"?"Signed CSV":"Debit / credit CSV"}
            <small>Batch #{r.id} · {new Date(r.when).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short"})} · {r.who}</small>
            <small>{r.created} added · {r.matched} linked · {r.skipped} skipped{r.excluded.length>0 && " (including "+r.excluded.length+" excluded)"}</small></span>
          <span>{r.change!==null && <b>Change {money(r.change)}</b>} <ChevronDown size={15}/>
            <small>{r.after===null?"Earlier import": "Balance "+money(r.after)}</small>
            {r.checked && <small className="positive">Statement balance matched</small>}</span>
        </button>
        {expanded===r.id && <div className="import-detail">
          {r.change===null && <p className="ws-help">This older import has no balance snapshot. Amounts shown are current.</p>}
          {r.corrected>0 && <p className="ws-help">{r.corrected} corrected before confirmation</p>}
          {r.excluded.length>0 && <details className="exclusion-log">
            <summary>Excluded from this batch · {r.excluded.length}</summary>
            <div className="report-scroll">{r.excluded.map(x=><p key={x.line}>Row {x.line} · {reasons[x.reason]}</p>)}</div>
          </details>}
          {detail?.data && changes.length>0 && <button className="ws-link" aria-pressed={changesOnly}
            onClick={()=>showChanges(!changesOnly)}>{changesOnly?"Show all entries":"Show changed or unavailable only ("+changes.length+")"}</button>}
          {!detail ? <p role="status">Checking entries…</p> : !detail.data ? error :
            <div className="report-scroll">{(changesOnly && changes.length?changes:detail.data).map(t=><div className="report-row" key={t.id}>
              <span><b>{t.action} #{t.id}</b>
                {t.original && <small>At import · {describe(t.original)}</small>}
                {t.state==="unavailable" && <small className="rp-amber">No longer active in the ledger</small>}
                {t.current && t.state!=="unchanged" && <small className={t.state==="changed"?"rp-amber":""}>
                  {t.state==="changed"?"Changed":"Current"} · {describe(t.current)}</small>}
              </span>
              {t.current && <button className="ws-link" onClick={()=>go("transactions",{...initialQuery("transactions"),filters:{id:String(t.id)}})}>View #{t.id} →</button>}
            </div>)}</div>}
        </div>}
      </div>)}
      <div className="ws-actions">
        {!!pages.length && <button className="ws-link" onClick={()=>changePage(pages.slice(0,-1))}>← Previous page</button>}
        {next && <button className="ws-link" onClick={()=>changePage([...pages,next])}>Next page →</button>}
      </div>
    </>}
  </section>;
}
