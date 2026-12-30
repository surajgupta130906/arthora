import { useRef, useState } from "react";
import axios from "axios";
import { ArrowRight, FileSpreadsheet } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import { decimal, download, money, reviewTotals, units, type StatementRow } from "../lib/accounting";
import { useReport } from "../lib/useReport";
import { formatDate } from "../lib/format";
import { ProgressButton, Skeleton } from "./MotionControls";
import type { WorkspacePage } from "./workspaceNavigation";

type Preview = {
  columns:string[]; mapping:Record<string,string>; errors:string[]; rows:StatementRow[];
  balance:string; preview:string; matches:Record<string,{id:number;category:string;description:string}[]>;
};
type Account = {id:number;name:string;is_active:boolean;opening_date:string};
const labels:Record<string,string>={date:"Date",reference:"Unique reference",amount:"Signed amount",
  credit:"Credit / money in",debit:"Debit / money out",description:"Description (optional)",category:"Category (optional)"};

export default function StatementImport({token,orgId,revision,active,refresh,go}:{
  token:string; orgId:number; revision:number; active:boolean; refresh:()=>void; go:(page:WorkspacePage)=>void;
}) {
  const base="/workspaces/"+orgId;
  const [retry,attempt]=useState(1);
  const accounts=useReport<Account[]>(token,base+"/accounts",revision,active?retry:0,false,true);
  const [account,select]=useState("");
  const [layout,setLayout]=useState("signed");
  const [file,setFile]=useState<File>();
  const input=useRef<HTMLInputElement>(null);
  const [result,setResult]=useState<Preview>();
  const [mapping,setMapping]=useState<Record<string,string>>({});
  const [decisions,decide]=useState<Record<number,number>>({});
  const [closing,setClosing]=useState("");
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [snapshot,setSnapshot]=useState(-1);
  const [modified,modify]=useState(false);
  const candidates=accounts?.data?.filter(a=>a.is_active) ?? [];
  const selected=candidates.find(a=>a.id===Number(account));
  function reset(){
    setError(""); setResult(undefined); setNotice(""); setMapping({}); decide({}); modify(false);
  }
  function discard(){
    reset(); setFile(undefined); setClosing("");
    if(input.current) input.current.value="";
  }
  async function submit(commit:boolean){
    if(busy || !file || !selected) return;
    setBusy(commit?"confirm":"preview"); setError(""); setNotice("");
    try {
      if(file.size>1000000) throw new Error("Select a UTF-8 CSV under 1 MB.");
      const csv_text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
      const body={account_id:selected.id,csv_text,layout,mapping};
      const api=workspaceClient(token);
      if(!commit){
        const {data}=await api.post<Preview>(base+"/statements/preview",body);
        setResult(data); setMapping(data.mapping); decide({}); setSnapshot(revision); modify(false);
      }else{
        const {data}=await api.post<{created:number;matched:number;skipped:number}>(base+"/statements/confirm",
          {...body,preview:result?.preview,decisions});
        discard();
        setNotice("Statement reconciled · "+data.created+" added · "+data.matched+" linked · "+data.skipped+" already recorded.");
        refresh();
      }
    } catch(err) {
      modify(true);
      const detail=axios.isAxiosError(err) && err.response?.data?.detail;
      setError(typeof detail==="string" ? detail : axios.isAxiosError(err) ?
        "Couldn’t verify this request. Check the ledger and preview again before retrying." :
        "Use a UTF-8 CSV file up to 1 MB.");
    } finally { setBusy(""); }
  }
  function template(){
    const date = new Date().toLocaleDateString("sv-SE",{timeZone:"Asia/Kolkata"});
    download("example-"+layout,[
      ["Reference","Date",...(layout==="signed"?["Amount"]:["Debit","Credit"]),"Category","Description"],
      ["SAMPLE-01",date,...(layout==="signed"?[12500]:["",12500]),"Sales","Fictional receipt"],
      ["SAMPLE-02",date,...(layout==="signed"?[-2500]:[2500,""]),"Transport","Fictional delivery"],
    ]);
  }
  const review=result && !modified && snapshot===revision && !result.errors.length ? result : undefined;
  const totals=review && reviewTotals(review.rows,decisions,review.balance);
  const validClosing=/^-?\d{1,15}(\.\d{1,4})?$/.test(closing);
  const diff=totals && validClosing ? units(totals.after)-units(closing) : 0n;
  return <div className="statement">
    {notice && <div className="ws-notice" role="status">{notice} <button className="ws-link" onClick={()=>go("transactions")}>View transactions →</button></div>}
    <section className="panel ws-card">
      <div className="ins-tools"><h2><FileSpreadsheet size={19}/> Connect a statement</h2>
        <button className="ws-link" onClick={template}>Download example CSV</button></div>
      <p className="ws-help">Use a bank or accounting export for one INR account. Each row needs a unique reference and a date in DD/MM/YYYY or YYYY-MM-DD. Up to 1,000 rows and 1 MB. Use the example only in a test workspace.</p>
      {!accounts ? <Skeleton kind="search" label="Loading accounts…"/> : !accounts.data ?
        <button className="ws-link" onClick={()=>attempt(n=>n+1)}>Reload accounts</button> :
        !candidates.length ? <button className="ws-link" onClick={()=>go("accounts")}>Create or activate an account first →</button> :
        <div className="ws-form">
          <label>Destination account<select value={account} disabled={!!busy} onChange={e=>{select(e.target.value); reset();setClosing("");}}>
            <option value="">Select account</option>{candidates.map(a=><option key={a.id} value={a.id}>{a.name} · #{a.id}</option>)}</select></label>
          <label>Amount format<select value={layout} disabled={!!busy} onChange={e=>{setLayout(e.target.value);reset();}}>
            <option value="signed">Signed (+ in / − out)</option><option value="split">Debit and credit columns</option></select></label>
          <label>CSV statement<input type="file" ref={input} accept=".csv,text/csv" disabled={!!busy}
            onChange={e=>{reset();setFile(e.target.files?.[0]);setClosing("");}}/></label>
        </div>}
      {result && <div className="ws-form">
        <p className="ws-help">Check each column. After a change, preview the file again. An empty category becomes Uncategorised.</p>
        {Object.keys(result.mapping).map(field=><label key={field}>{labels[field]}<select disabled={!!busy}
          value={mapping[field]} onChange={e=>{setMapping({...mapping,[field]:e.target.value});modify(true);setError("");}}>
          <option value="">Choose column</option>{result.columns.map(h=><option key={h}>{h}</option>)}</select></label>)}
      </div>}
      <div className="ws-actions">
        <ProgressButton busy={busy==="preview"} pending="Checking…" disabled={!selected || !file || !!busy} onClick={()=>submit(false)}>
          {result?"Preview again":"Preview statement"}</ProgressButton>
        {file && <button className="ws-link" disabled={!!busy} onClick={discard}>Clear file · {file.name}</button>}
        <small className="ws-help">Preview sends the file to your Arthora server. It does not post transactions.</small>
      </div>
      {error && <p role="alert" className="ws-alert">{error}</p>}
      {result && snapshot!==revision && <p role="status">Records changed. Preview again before confirming.</p>}
      {result && !modified && result.errors.length>0 && <div role="alert" className="ws-alert">
        <b>No changes made. Resolve these issues and preview again.</b>
        <div className="report-scroll">{result.errors.map((e,i)=><p key={i}>{e}</p>)}</div></div>}
    </section>
    {review && totals && <section className="panel ws-card">
      <h2>Review {review.rows.length} rows · {selected?.name}</h2>
      <p className="ws-help">Same date, direction and amount? Check the details before linking to an existing transaction. Linking never moves cash twice. Previously reconciled references are skipped.</p>
      <div className="report-scroll">{review.rows.map(row=><div className="report-row" key={row.line}>
        <span><b>{row.reference}</b> · {row.category}<small>{formatDate(row.date)} · {row.description}</small></span>
        <span><b>{money(row.amount)}</b><small>{row.status==="known" ? "Already recorded #"+row.transaction_id :
          row.status==="new" ? "New transaction" : "Possible match"}</small></span>
        {row.status==="review" && <div className="ws-form"><label>Reconcile {row.reference}
          <select value={decisions[row.line]??""} disabled={!!busy} onChange={e=>decide({...decisions,[row.line]:Number(e.target.value)})}>
            <option disabled value="">Review possible matches</option>
            {review.matches[row.group!].map(tx=><option key={tx.id} value={tx.id}>Link #{tx.id} · {tx.category} · {tx.description}</option>)}
            <option value="0">Separate transaction · add it</option></select></label></div>}
      </div>)}</div>
      <div aria-live="polite"><b>{totals.additions} new · {totals.matched} links · {totals.skipped} skipped</b>
        {totals.duplicate ? <p className="rp-amber">One ledger entry can only be linked once.</p> :
          totals.undecided ? <p className="rp-amber">{totals.undecided} rows still need a decision.</p> :
          <p className="statement-net">{money(review.balance)} <ArrowRight size={18}/> {money(totals.after)} <small>Change {money(totals.net)}</small></p>}</div>
      {!totals.undecided && !totals.duplicate && <>
        <div className="ws-form"><label>Statement balance today (optional, ₹)<input type="number" step=".0001"
          value={closing} disabled={!!busy} onChange={e=>setClosing(e.target.value)}/></label></div>
        {closing && <p role="status" className={diff||!validClosing?"rp-amber":"positive"}>{!validClosing?"Check the balance.":
          diff ? "Projected cash minus statement balance is "+money(decimal(diff))+". Check missing or duplicate entries.":"Projected balance matches the statement."}</p>}
      </>}
      {totals.skipped===review.rows.length ? <p>All rows are already reconciled.</p> : <div className="ws-actions">
        <ProgressButton busy={busy==="confirm"} pending="Importing…" disabled={!!busy || !selected || !!totals.undecided ||
          totals.duplicate || !!(closing && (!validClosing || diff))} onClick={()=>submit(true)}>Confirm reconciliation</ProgressButton>
        <small className="ws-help">Saves new entries and links in one operation. No automatic balance corrections.</small>
      </div>}
    </section>}
  </div>;
}
