import { useState } from "react";
import { ArrowUpRight, Download, Printer } from "lucide-react";
import { useReport } from "../lib/useReport";
import { decimal, download, money, units } from "../lib/accounting";
import { formatDate } from "../lib/format";
import { initialQuery, type Query } from "../lib/recordQuery";
import type { WorkspacePage } from "./workspaceNavigation";
import { PillGroup, Skeleton } from "./MotionControls";
import ImportHistory from "./ImportHistory";
import StatementImport from "./StatementImport";
import "./Reports.css";

type Go = (target:WorkspacePage, query?:Query)=>void;
type Entry = {id:number; account:string; account_id:number; date:string; amount:string;
  kind:string; category:string; description:string};
type Cash = {start:string; end:string; accounts:{id:number;name:string}[]; entries:Entry[];
  categories:{category:string; received:string; spent:string}[];
  totals:Record<"opening"|"introduced"|"received"|"spent"|"corrections"|"net"|"closing",string>};
type OpenItem = {id:number; name:string; amount:string; due:string; kind:"payable"|"receivable"; days:number; bucket:string};
type Props = {token?:string; orgId?:number; revision:number; writable?:boolean; go:Go; refresh?:()=>void; name:string};

function Cards({values}:{values:[string,string,string?][]}){
  return <div className="report-cards">{values.map(([label,value,tone])=>
    <div className="panel" key={label}><span>{label}</span><strong className={tone}>{money(value)}</strong></div>)}</div>;
}
function Export({onClick,label}:{onClick:()=>void;label:string}){
  return <button className="ws-secondary" onClick={onClick}><Download size={16}/>{label}</button>;
}
function LoadError({retry}:{retry:()=>void}){
  return <div className="ws-alert" role="alert">Couldn’t load the report. Check the filters and connection.
    <button className="ws-link" onClick={retry}>Try again</button></div>;
}
const today = () => new Date().toLocaleDateString("sv-SE",{timeZone:"Asia/Kolkata"});
function lastMonth(){
  const d=new Date(today()+"T00:00:00Z");
  d.setUTCDate(d.getUTCDate()-29);
  return d.toISOString().slice(0,10);
}

export default function Reports({token="",orgId,revision,writable,go,refresh,name}:Props){
  const [tab,select]=useState("Cash report");
  const [start,setStart]=useState(lastMonth);
  const [end,setEnd]=useState(today);
  const [account,setAccount]=useState("");
  const [retry,attempt]=useState(1);
  const [kind,setKind]=useState("receivable");
  const [bucket,setBucket]=useState("");
  const base=orgId?"/workspaces/"+orgId:"/demo";
  const valid=start.length===10 && end.length===10 && start<=end && end<=today();
  const cash=useReport<Cash>(token,base+"/reports/cash?start="+start+"&end="+end+(account?"&account_id="+account:""),
    revision,valid && tab==="Cash report"?retry:0);
  const dues=useReport<{as_of:string;items:OpenItem[]}>(token,base+"/reports/outstanding",revision,tab==="Outstanding"?retry:0);
  const refreshReport=()=>attempt(n=>n+1);
  const tabs=["Cash report","Outstanding",...(writable?["Import statement"]:[]),...(orgId?["Import history"]:[])];
  const printable=tab==="Cash report" || tab==="Outstanding";
  return <div className="reports">
    <div className="ins-tools report-actions">
      <PillGroup label="Report type">{tabs.map(t=><button key={t} aria-pressed={tab===t} onClick={()=>select(t)}>{t}</button>)}</PillGroup>
      {printable && <button className="ws-secondary" disabled={tab==="Cash report"? !valid||!cash?.data: !dues?.data}
        onClick={()=>window.print()}><Printer size={16}/>Print / Save PDF</button>}
    </div>
    {printable && <h2 className="print-name">{name} · {tab} · INR</h2>}
    {tab==="Cash report" && <>
      <section className="panel ws-form report-actions">
        <label>From<input type="date" max={today()} value={start} onChange={e=>setStart(e.target.value)}/></label>
        <label>Through<input type="date" max={today()} value={end} onChange={e=>setEnd(e.target.value)}/></label>
        <label>Cash account<select value={account} onChange={e=>setAccount(e.target.value)}>
          <option value="">All accounts</option>
          {account && !cash?.data && <option value={account}>Account #{account}</option>}
          {cash?.data?.accounts.map(a=><option key={a.id} value={a.id}>{a.name} · #{a.id}</option>)}
        </select></label>
      </section>
      {!valid ? <p role="alert">Choose a start and end date through today.</p>
        : !cash ? <Skeleton kind="overview" label="Preparing cash report…"/>
        : !cash.data ? <LoadError retry={refreshReport}/>
        : <CashReport report={cash.data} account={account} go={go} name={name}/>}
    </>}
    {tab==="Outstanding" && (!dues ? <Skeleton kind="records" label="Checking outstanding amounts…"/>
      : !dues.data ? <LoadError retry={refreshReport}/> : <Outstanding {...dues.data} name={name} go={go}
        kind={kind} setKind={setKind} bucket={bucket} setBucket={setBucket}/>)}
    {orgId && <ImportHistory token={token} orgId={orgId} active={tab==="Import history"} revision={revision} go={go}/>}
    {writable && orgId && refresh && <div hidden={tab!=="Import statement"}>
      <StatementImport token={token} orgId={orgId} active={tab==="Import statement"} revision={revision} refresh={refresh} go={go}/>
    </div>}
  </div>;
}

function CashReport({report:r,go,account,name}:{report:Cash;go:Go;account:string;name:string}){
  const t=r.totals;
  const scope=account ? r.accounts.find(a=>a.id===Number(account))?.name+" #"+account : "All accounts";
  const range=r.start+"-to-"+r.end;
  const rows = [
    ["Workspace","From","Through","Scope","Opening INR","Opened during period","Received","Spent","Net flow","Corrections","Closing INR"],
    [name,r.start,r.end,scope,t.opening,t.introduced,t.received,t.spent,t.net,t.corrections,t.closing],
    [],["Category","Received INR","Spent INR"],...r.categories.map(c=>[c.category,c.received,c.spent]),
  ];
  return <>
    <div className="ins-tools">
      <h2>{formatDate(r.start)} – {formatDate(r.end)} · {scope}</h2>
      <div className="ws-actions report-actions"><Export label="Summary CSV" onClick={()=>download("summary-"+range,rows)}/>
        <Export label="Ledger CSV" onClick={()=>download("ledger-"+range,[
          ["ID","Account ID","Account","Date","Movement","Category","Description","Signed amount INR"],
          ...r.entries.map(e=>[e.id,e.account_id,e.account,e.date,e.kind,e.category,e.description,e.amount])])}/></div>
    </div>
    <Cards values={[["Money in",t.received,"positive"],["Money out",t.spent,"rp-amber"],["Net cash flow",t.net],
      ["Closing cash",t.closing,units(t.closing)<0n?"negative":""]]}/>
    <div className="report-columns">
      <section className="panel">
        <h2>How the balance changed</h2>
        <p className="ws-help">New account balances and manual corrections affect cash separately from income and expenses.</p>
        {([["Opening cash",t.opening],["Accounts opened later",t.introduced],["Net cash flow",t.net],
          ["Balance corrections",t.corrections],["Closing cash",t.closing]]).map(([label,value])=>
          <div className="report-row" key={label}><span>{label}</span><b>{money(value)}</b></div>)}
      </section>
      <section className="panel"><h2>Cash by category</h2>
        {!r.categories.length ? <p className="ws-help">No income or spending in this period.</p> :
          <div className="report-scroll"><table><thead><tr><th>Category</th><th>Received</th><th>Spent</th></tr></thead>
            <tbody>{r.categories.map(c=><tr key={c.category}><td>{c.category}</td><td>{money(c.received)}</td><td>{money(c.spent)}</td></tr>)}</tbody></table></div>}
      </section>
    </div>
    <section className="panel"><h2>Ledger · {r.entries.length} entries</h2>
      {!r.entries.length && <p className="ws-help">No transactions in this selection.</p>}
      <div className="report-scroll">{r.entries.slice().reverse().map(e=>
        <button className="report-row" key={e.id} onClick={()=>go("transactions",{...initialQuery("transactions"),filters:{id:String(e.id)}})}>
          <span><b>{e.category}</b> · {e.account}<small>{formatDate(e.date)} · #{e.id} · {e.description || e.kind}</small></span>
          <b>{money(e.amount)} <ArrowUpRight size={15}/></b>
        </button>)}</div>
    </section>
  </>;
}

function Outstanding({items,as_of,kind,setKind,bucket,setBucket,go,name}:{items:OpenItem[];as_of:string;kind:string;
  setKind:(v:string)=>void;bucket:string;setBucket:(v:string)=>void;go:Go;name:string}){
  const rows=items.filter(i=>i.kind===kind && (!bucket || bucket===i.bucket));
  const sum=(test:(i:OpenItem)=>boolean)=>decimal(rows.reduce((n,i)=>n+(test(i)?units(i.amount):0n),0n));
  const incoming=kind==="receivable";
  const section=incoming?"expected-payments":"budgets";
  return <>
    <div className="ins-tools report-actions">
      <PillGroup label="Outstanding type">{["receivable","payable"].map(k=>
        <button key={k} aria-pressed={kind===k} onClick={()=>setKind(k)}>{k==="receivable"?"To collect":"To pay"}</button>)}</PillGroup>
      <div className="ws-form"><select aria-label="Age of outstanding items" value={bucket} onChange={e=>setBucket(e.target.value)}>
        <option value="">All due dates</option>{["Upcoming","Due today","1–30 days","31–60 days","61+ days"].map(b=>
          <option key={b} value={b}>{b}{b.includes("days")?" overdue":""}</option>)}</select></div>
      <Export label="Outstanding CSV" onClick={()=>download(kind+"-"+as_of,[
        ["Workspace","As of","Type","ID","Name","Due","Days overdue","Age","Outstanding INR"],
        ...rows.map(i=>[name,as_of,i.kind,i.id,i.name,i.due,Math.max(i.days,0),i.bucket,i.amount])])}/>
    </div>
    <h2>{incoming?"To collect":"To pay"} · {bucket || "All due dates"} · {formatDate(as_of)}</h2>
    <Cards values={[["Outstanding",sum(()=>true)],["Overdue",sum(i=>i.days>0),"rp-amber"],
      ["Due today",sum(i=>i.days===0)],["Upcoming",sum(i=>i.days<0)]]}/>
    <section className="panel"><h2>{incoming?"Customer invoices":"Bills and budgets"} · {rows.length}</h2>
      <p className="ws-help">Current unpaid amounts across the workspace. Partial payments have been deducted.</p>
      {!rows.length && <p>No open items in this group.</p>}
      <div className="report-scroll">{rows.map(i=><button className="report-row" key={i.id}
        onClick={()=>go(section,{...initialQuery(section),filters:{id:String(i.id)}})}>
        <span><b>{i.name}</b><small>#{i.id} · Due {formatDate(i.due)}</small></span>
        <span><b>{money(i.amount)} <ArrowUpRight size={15}/></b><small className={i.days>0?"rp-amber":""}>
          {i.days>0 ? i.days+" days overdue" : i.bucket}</small></span>
      </button>)}</div>
    </section>
  </>;
}
