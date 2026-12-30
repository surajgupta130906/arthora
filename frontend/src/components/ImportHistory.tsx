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
  change:string|null; after:string|null; checked:boolean;
};
type Snapshot = { account_id:number; date:string; amount:string };
type Movement = { id:number; action:string; current:Snapshot|null; original:Snapshot|null;
  state:"changed"|"unchanged"|"unavailable"|"current" };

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
  const cursor=pages.at(-1);
  const list=useReport<{items:Receipt[];before:number|null}>(token,base+(cursor?"?before="+cursor:""),revision,active?retry:0);
  const detail=useReport<Movement[]>(token,base+"/"+expanded,revision,active&&expanded?retry:0);
  const error=<p role="alert">Couldn’t load import history. <button className="ws-link" onClick={()=>attempt(n=>n+1)}>Retry</button></p>;
  const next=list?.data?.before;
  function changePage(values:number[]){ open(undefined); setPages(values); }
  return <section className="panel import-history" hidden={!active}>
    <h2><History size={19}/> Import history</h2>
    <p className="ws-help">Confirmed imports only. Open a batch to compare the original amounts with today’s ledger.</p>
    {!list ? <p role="status">Loading imports…</p> : !list.data ? error : <>
      {!list.data.items.length && <p>No confirmed statements yet.</p>}
      {list.data.items.map(r=><div key={r.id}>
        <button className="report-row" aria-expanded={expanded===r.id} onClick={()=>open(expanded===r.id?undefined:r.id)}>
          <span><b>{r.account||"Account"} #{r.account_id}</b> · {r.source==="zoho"?"Zoho Books":r.layout==="signed"?"Signed CSV":"Debit / credit CSV"}
            <small>Batch #{r.id} · {new Date(r.when).toLocaleString("en-IN",{dateStyle:"medium",timeStyle:"short"})} · {r.who}</small>
            <small>{r.created} added · {r.matched} linked · {r.skipped} skipped</small></span>
          <span>{r.change!==null && <b>Change {money(r.change)}</b>} <ChevronDown size={15}/>
            <small>{r.after===null?"Earlier import": "Balance "+money(r.after)}</small>
            {r.checked && <small className="positive">Statement balance matched</small>}</span>
        </button>
        {expanded===r.id && <div className="import-detail">
          {r.change===null && <p className="ws-help">This older import has no balance snapshot. Amounts shown are current.</p>}
          {!detail ? <p role="status">Checking entries…</p> : !detail.data ? error :
            <div className="report-scroll">{detail.data.map(t=><div className="report-row" key={t.id}>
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
        {!!pages.length && <button className="ws-link" onClick={()=>changePage(pages.slice(0,-1))}>← Newer</button>}
        {next && <button className="ws-link" onClick={()=>changePage([...pages,next])}>Older →</button>}
      </div>
    </>}
  </section>;
}
