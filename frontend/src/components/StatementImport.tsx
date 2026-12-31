import ZohoMonitor from "./ZohoMonitor";
import ZohoStatus, { type ZohoSetup } from "./ZohoStatus";
import StatementConflicts from "./StatementConflicts";
import { initialQuery, type Query } from "../lib/recordQuery";
import StatementFields, { type Changes } from "./StatementFields";
import { useRef, useState } from "react";
import axios from "axios";
import { ArrowRight, FileSpreadsheet } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import { statementPeriodIssue, statementStart, restoreReferences, keepNonMoneyEdits, missingStatementFields, statementLabels as labels, decimal, download, money, reviewTotals, units, type StatementRow } from "../lib/accounting";
import { useReport } from "../lib/useReport";
import { formatDate } from "../lib/format";
import { ProgressButton, Skeleton } from "./MotionControls";
import type { WorkspacePage } from "./workspaceNavigation";

const businessDate=()=>new Date().toLocaleDateString("sv-SE",{timeZone:"Asia/Kolkata"});

type Preview = {
  layout:"signed"|"split";
  source_rows?:{line:number;cells:string[]}[];
  columns:string[]; sample?:string[][]; mapping:Record<string,string>; errors:string[]; rows:StatementRow[];
  balance:string; preview:string; matches:Record<string,{id:number;category:string;description:string;linked:boolean}[]>;
};
type Profile = {id:number;name:string;account_id:number;layout:string;mapping:Record<string,string>};
type Account = {id:number;name:string;is_active:boolean;opening_date:string};
export default function StatementImport({token,orgId,revision,active,refresh,go}:{
  token:string; orgId:number; revision:number; active:boolean; refresh:()=>void; go:(page:WorkspacePage,query?:Query)=>void;
}) {
  const base="/workspaces/"+orgId;
  const [retry,attempt]=useState(1);
  const accounts=useReport<Account[]>(token,base+"/accounts",revision,active?retry:0,false,true);
  const [version,reload]=useState(1);
  const profiles=useReport<Profile[]>(token,base+"/statements/mappings",revision,active?version:0,false,true);
  const connection=useReport<ZohoSetup>(token,base+"/statements/zoho/connections",revision,active?retry:0);
  const [profileId,choose]=useState("");
  const [profileName,rename]=useState("");
  const [mappingNotice,inform]=useState("");
  const [zoho,setZoho]=useState(false);
  const today=businessDate();
  const [start,setStart]=useState(today);
  const [end,setEnd]=useState(today);
  const [account,select]=useState("");
  const [layout,setLayout]=useState("signed");
  const [formatHint,setFormatHint]=useState("");
  const [detectLayout,detect]=useState(true);
  const [file,setFile]=useState<File>();
  const input=useRef<HTMLInputElement>(null);
  const [result,setResult]=useState<Preview>();
  const [edits,setEdits]=useState<Changes>({});
  const [mapping,setMapping]=useState<Record<string,string>>({});
  const [decisions,decide]=useState<Record<number,number>>({});
  const [excluded,exclude]=useState(new Set<number>());
  const [closing,setClosing]=useState("");
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [snapshot,setSnapshot]=useState(-1);
  const [modified,modify]=useState(false);
  const activeAccounts=accounts?.data?.filter(a=>a.is_active) ?? [];
  const mapped=connection?.data?.accounts??[];
  const candidates=zoho?activeAccounts.filter(a=>mapped.some(m=>m.account_id===a.id)):activeAccounts;
  // A single connection may finish loading after the source has changed.
  const destination=zoho && mapped.length===1?String(mapped[0].account_id):account;
  const selected=candidates.find(a=>a.id===Number(destination));
  const choices=profiles?.data?.filter(p=>p.account_id===Number(account)) ?? [];
  const profile=choices.find(p=>p.id===Number(profileId));
  const connected=mapped.length>0;
  const periodIssue=zoho && selected?statementPeriodIssue(start,end,today,selected.opening_date):"";
  const sourceRows=result?.source_rows??[];
  const unmapped=Object.keys(mapping).filter(k=>!["category","description"].includes(k) && !mapping[k]);
  const missing=missingStatementFields(unmapped,sourceRows,edits);
  const assigned=Object.values(mapping).filter(Boolean);
  const duplicate=new Set(assigned).size!==assigned.length;
  const ready=selected && (zoho?connected && !periodIssue:file);
  function view(id:number){
    go("transactions",{...initialQuery("transactions"),filters:{id:String(id)}});
  }
  function revise(next:Changes){
    setEdits(next); exclude(new Set()); modify(true); setError(""); inform(""); decide({});
  }
  function toggle(line:number){
    const next=new Set(excluded);
    if(next.has(line)) next.delete(line);
    else next.add(line);
    exclude(next); decide({}); setError("");
  }
  function reset(){
    exclude(new Set());
    setFormatHint(""); detect(true); inform(""); setError(""); setResult(undefined); setNotice(""); setMapping({}); setEdits({}); decide({}); modify(false);
  }
  function period(days:number){
    reset(); setClosing(""); setEnd(today);
    setStart(statementStart(today,days,selected?.opening_date??""));
  }
  function discard(){
    reset(); setFile(undefined); setClosing(""); rename("");
    if(input.current) input.current.value="";
  }
  function apply(id:string){
    reset(); choose(id);
    const saved=choices.find(p=>p.id===Number(id));
    if(saved) setLayout(saved.layout);
  }
  function changeLayout(next:string){
    const kept=keepNonMoneyEdits(edits);
    setLayout(next); apply(""); setEdits(kept);
    // An explicit change on a preview allows manually mapping unusual headers.
    detect(!result);
    if(result) setFormatHint("Amount format changed. Date and text edits are kept. Preview to check the amount columns.");
  }
  async function manage(remove:boolean){
    if(busy || !selected || (remove && !window.confirm("Remove this saved mapping for everyone in the workspace? Existing imports will stay intact."))) return;
    setBusy("profile"); inform(""); setError("");
    const api=workspaceClient(token), path=base+"/statements/mappings";
    try {
      if(remove) {
        await api.delete(path+"/"+profileId);
        apply("");
      } else {
        await api.post(path,{account_id:selected.id,name:profileName.trim(),layout,mapping});
        rename("");
      }
      inform(remove?"Mapping removed.":"Mapping saved for this account.");
      reload(n=>n+1);
    } catch(err) {
      const detail=axios.isAxiosError(err) && err.response?.data?.detail;
      inform(typeof detail==="string" ? detail : "Couldn’t update the mapping. Try again.");
    } finally {setBusy("");}
  }
  async function submit(commit:boolean){
    if(busy || !selected || !ready) return;
    setBusy(commit?"confirm":"preview"); setError(""); setNotice("");
    try {
      const path=base+"/statements"+(zoho?"/zoho":"");
      let body;
      if(zoho){
        body={account_id:selected.id,start,end};
      }else{
        if(!file || !file.size || file.size>1000000){
          setError(file?.size?"Select a CSV up to 1 MB.":"This file is empty. Choose a CSV with a header and data rows.");
          return;
        }
        const csv_text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
        body={account_id:selected.id,csv_text,layout,edits,exclude_conflicts:[...excluded],mapping:result?mapping:profile?.mapping??{}};
      }
      const api=workspaceClient(token);
      if(!commit){
        const {data}=await api.post<Preview>(path+"/preview",body,
          !zoho && detectLayout ? {params:{detect_layout:true}} : undefined);
        if(!zoho && data.layout && data.layout!==layout){
          setLayout(data.layout); choose("");
          setFormatHint(data.layout==="signed"
            ?"Detected a single Amount column. Positive values are money in and negative values are money out."
            :"Detected separate Debit and Credit columns. Check the amounts before confirming.");
        }
        detect(false);
        setResult(data); setMapping(data.mapping); decide({}); setSnapshot(revision); modify(false);
      }else{
        const {data}=await api.post<{created:number;matched:number;skipped:number}>(path+"/confirm",
          {...body,preview:result?.preview,decisions,closing:closing||null});
        discard();
        setNotice("Statement reconciled · "+data.created+" added · "+data.matched+" linked · "+data.skipped+" skipped.");
        refresh();
      }
    } catch(err) {
      exclude(new Set());
      modify(true);
      const detail=axios.isAxiosError(err) && err.response?.data?.detail;
      const validation=Array.isArray(detail)?detail.map(item=>{
        const field=item.loc?.[1];
        const name=({account_id:"Destination account",csv_text:"CSV file",layout:"Amount format",
          mapping:"Column mapping",closing:"Statement balance"} as Record<string,string>)[field]??"Statement";
        return name+" · "+item.msg;
      }).join(" "):"";
      setError(typeof detail==="string" ? detail : validation || (axios.isAxiosError(err) ?
        "Couldn’t verify this request. Check the ledger and preview again before retrying." :
        "Use a UTF-8 CSV file up to 1 MB."));
    } finally { setBusy(""); }
  }
  function template(){
    const date = businessDate();
    download("example-"+layout,[
      ["Reference","Date",...(layout==="signed"?["Amount"]:["Debit","Credit"]),"Category","Description"],
      ["SAMPLE-01",date,...(layout==="signed"?[12500]:["",12500]),"Sales","Fictional receipt"],
      ["SAMPLE-02",date,...(layout==="signed"?[-2500]:[2500,""]),"Transport","Fictional delivery"],
    ]);
  }
  const conflicts=result?.rows.filter(r=>r.conflict)??[];
  const dirty=conflicts.some(row=>excluded.has(row.line)!==(row.status==="excluded"));
  const review=!dirty && result && result.preview && !modified && !missing.length && !duplicate &&
    snapshot===revision && !result.errors.length ? result : undefined;
  const totals=review && reviewTotals(review.rows,decisions,review.balance);
  const validClosing=/^-?\d{1,15}(\.\d{1,4})?$/.test(closing);
  const diff=totals && validClosing ? units(totals.after)-units(closing) : 0n;
  return <div className="statement">
    {notice && <div className="ws-notice" role="status">{notice} <button className="ws-link" onClick={()=>go("transactions")}>View transactions →</button></div>}
    <section className="panel ws-card">
      <div className="ins-tools"><h2><FileSpreadsheet size={19}/> Connect a statement</h2>
        {!zoho && <button className="ws-link" onClick={template}>Download example CSV</button>}</div>
      <div className="ws-form">
        <label>Import source<select value={zoho?"zoho":"csv"} disabled={!!busy}
          onChange={e=>{const on=e.target.value==="zoho";discard();choose("");setZoho(on);select("");
            setStart(today);setEnd(today);}}>
          <option value="csv">CSV file</option><option value="zoho">Zoho Books India</option></select></label>
      </div>
      {zoho ? <ZohoStatus data={connection?.data} loading={!connection} busy={!!busy}
        retry={()=>{discard();select("");attempt(n=>n+1);}} orgId={orgId} account={Number(destination)} accounts={activeAccounts}/> :
      <p className="ws-help">Use a comma, semicolon or tab-separated export for one INR account. Each row needs a unique reference and a date in DD/MM/YYYY or YYYY-MM-DD. Up to 1,000 rows and 1 MB. Use the example only in a test workspace.</p>}
      {zoho && !connected ? null : !accounts ? <Skeleton kind="search" label="Loading accounts…"/> : !accounts.data ?
        <button className="ws-link" onClick={()=>attempt(n=>n+1)}>Reload accounts</button> :
        !candidates.length ? <button className="ws-link" onClick={()=>go("accounts")}>Create or activate an account first →</button> :
        <div className="ws-form">
          <label>Destination account<select value={destination} disabled={!!busy || (zoho && mapped.length===1)} onChange={e=>{
            if(e.target.value==="manage"){go("accounts");return;}
            select(e.target.value);apply("");setClosing("");rename("");
            if(zoho){setStart(today);setEnd(today);}
          }}>
            <option value="">Select account</option>{candidates.map(a=><option key={a.id} value={a.id}>{a.name} · #{a.id}</option>)}
            {!zoho && <option value="manage">+ Add or manage bank accounts…</option>}
          </select></label>
          {zoho ? <>
            <label>From date<input type="date" value={start} min={selected?.opening_date} max={end} disabled={!!busy}
              onChange={e=>{reset();setStart(e.target.value);setClosing("");}}/></label>
            <label>Through date<input type="date" value={end} min={start} max={today} disabled={!!busy}
              onChange={e=>{reset();setEnd(e.target.value);setClosing("");}}/></label>
            {selected && <div className="zoho-range">
              <span>Quick dates</span>
              <div className="ws-actions">{[1,7,30].map(days=><button type="button" className="ws-link" key={days}
                disabled={!!busy} onClick={()=>period(days)}>{days===1?"Today":"Last "+days+" days"}</button>)}</div>
              {periodIssue && <small role="alert" className="rp-amber">{periodIssue}</small>}
            </div>}
          </> : <>
          <label>Amount format<select value={layout} disabled={!!busy} onChange={e=>changeLayout(e.target.value)}>
            <option value="signed">Signed (+ in / − out)</option><option value="split">Debit and credit columns</option></select></label>
          <label>CSV statement<input type="file" ref={input} accept=".csv,text/csv" disabled={!!busy}
            onChange={e=>{reset();setFile(e.target.files?.[0]);setClosing("");}}/></label>
          </>}
        </div>}
      {zoho && selected && <ZohoMonitor key={orgId+"-"+selected.id} token={token}
        path={base+"/statements/zoho/monitor/"+selected.id} active={active} busy={!!busy}
        applyDates={(from,to)=>{reset();setClosing("");setStart(from);setEnd(to);
          setFormatHint("Dates selected. Preview Zoho entries to check the latest amounts.");}}/>}
      {formatHint && <p role="status" className="ws-help">{formatHint}</p>}
      {!zoho && selected && choices.length>0 && <div className="ws-form mapping-tools">
        <label>Saved mapping<select value={profileId} disabled={!!busy} onChange={e=>apply(e.target.value)}>
          <option value="">Detect columns automatically</option>
          {choices.map(c=><option key={c.id} value={c.id}>{c.name} · {c.layout==="split"?"Debit / credit":"Signed"}</option>)}
        </select></label>
        {profile && <button className="ws-link" disabled={!!busy} onClick={()=>manage(true)}>Remove mapping</button>}
        {profile && <small>If headings have changed, choose automatic detection and map the new columns.</small>}
      </div>}
      {!zoho && profiles && !profiles.data && <button className="ws-link" onClick={()=>reload(n=>n+1)}>Reload saved mappings</button>}
      {!zoho && result && <>
        {!!result.sample?.length && <div className="csv-sample">
          <h3>File preview · {result.columns.length} columns</h3>
          <p className="ws-help">First {result.sample.length===1?"data row":result.sample.length+" data rows"} from {file?.name}. Nothing has been posted.</p>
          <div className="report-scroll" role="region" aria-label="CSV sample" tabIndex={0}>
            <table><thead><tr>{result.columns.map(h=><th scope="col" key={h}>{h}</th>)}</tr></thead>
              <tbody>{result.sample.map((cells,i)=><tr key={i}>{result.columns.map((h,j)=>
                <td key={h}>{cells[j]||"—"}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>}
        <StatementFields token={token} base={base} revision={revision} busy={!!busy} start={selected?.opening_date??""}
          today={today} columns={result.columns} rows={sourceRows} mapping={mapping} edits={edits} missing={missing}
          change={(next,columns)=>{
            revise(next); if(columns) setMapping(columns);
          }}/>
        {duplicate && <p className="rp-amber" role="alert">A column is selected twice. Clear one selection.</p>}
        {modified && <p className="rp-amber" role="status">{missing.length?
          "Still needed: "+missing.map(k=>labels[k]).join(", ")+". Check Amount format or preview for details.":"Choose Preview again to check your edits."}</p>}
        {review && <p className="ws-help" role="status">Extracted {review.rows.length} {review.rows.length===1?"transaction":"transactions"}. Review the amounts below before confirming.</p>}
      </>}
      {!zoho && review && !unmapped.length && <div className="ws-form mapping-tools">
        <label>Save this mapping as<input value={profileName} maxLength={60} disabled={!!busy}
          placeholder="e.g. Monthly bank export" onChange={e=>rename(e.target.value)}/></label>
        <button className="ws-link" disabled={!profileName.trim()||!!busy} onClick={()=>manage(false)}>Save mapping</button>
        <small>Only column names and format are saved. Custom values apply to this import only.</small>
      </div>}
      {mappingNotice && <p role="status">{mappingNotice}</p>}
      {!zoho && !modified && conflicts.length>0 && <StatementConflicts rows={conflicts}
        excluded={excluded} dirty={dirty} busy={!!busy} toggle={toggle} view={view}
        restore={lines=>revise(restoreReferences(edits,lines))}/>}
      {(!zoho || connected) && <div className="ws-actions">
        <ProgressButton busy={busy==="preview"} pending="Checking…" disabled={!ready || !!busy} onClick={()=>submit(false)}>
          {result?"Preview again":zoho?"Preview Zoho entries":"Preview statement"}</ProgressButton>
        {file && <button className="ws-link" disabled={!!busy} onClick={discard}>Clear file · {file.name}</button>}
        <small className="ws-help">{zoho?"Preview reads Zoho without posting transactions.":"Preview sends the file to your Arthora server. It does not post transactions."}</small>
      </div>}
      {error && <p role="alert" className="ws-alert">{error}</p>}
      {result && snapshot!==revision && <p role="status">Records changed. Preview again before confirming.</p>}
      {result && !modified && (zoho || !conflicts.length) && result.errors.length>0 && <div role="alert" className="ws-alert">
        <b>No changes made. Resolve these issues and preview again.</b>
        <div className="report-scroll">{result.errors.map((e,i)=><p key={i}>{e}</p>)}</div></div>}
    </section>
    {review && totals && <section className="panel ws-card">
      <h2>Review {review.rows.length} {review.rows.length===1?"row":"rows"} · {selected?.name}</h2>
      <p className="ws-help">Same date, direction and amount? Check the details before linking to an existing transaction. Linking keeps the existing transaction and its category and description. It never moves cash twice. Previously reconciled references are skipped.</p>
      <div className="report-scroll">{review.rows.map(row=><div className="report-row" key={row.line}>
        <span><b>{row.reference}</b> · {row.category}
          {row.edited?.length && <small className="rp-amber">Edited · {row.edited.map(k=>labels[k].split(" (")[0]).join(", ")}</small>}
          <small>{formatDate(row.date)}{row.description && " · "+row.description}</small></span>
        <span><b>{money(row.amount)}</b>
          {row.status==="known" && row.transaction_id ?
            <button className="ws-link known-link" onClick={()=>view(row.transaction_id!)}>Already recorded #{row.transaction_id} →</button> :
            <small className={row.status==="excluded"?"rp-amber":""}>{row.status==="excluded"?"Excluded from this import":
              row.status==="new"?"New transaction":"Possible match"}</small>}
        </span>
        {row.status==="review" && <div className="ws-form"><label>Reconcile {row.reference}
          <select value={decisions[row.line]??""} disabled={!!busy} onChange={e=>decide({...decisions,[row.line]:Number(e.target.value)})}>
            <option disabled value="">Review possible matches</option>
            {review.matches[row.group!].map(tx=><option key={tx.id} value={tx.id} disabled={tx.linked}>{tx.linked?"Already linked":"Link"} #{tx.id} · {tx.category} · {tx.description}</option>)}
            {review.matches[row.group!].some(tx=>tx.linked) && <option value="-1">Already linked under another reference · skip this time</option>}
            <option value="0">Separate transaction · add it</option></select></label></div>}
      </div>)}</div>
      <div aria-live="polite"><b>{totals.additions} new · {totals.matched} links · {totals.skipped} skipped</b>
        {totals.duplicate ? <p className="rp-amber">One ledger entry can only be linked once.</p> :
          totals.undecided ? <p className="rp-amber">{totals.undecided===1?"1 row still needs":totals.undecided+" rows still need"} a decision.</p> :
          <p className="statement-net">{money(review.balance)} <ArrowRight size={18}/> {money(totals.after)} <small>Change {money(totals.net)}</small></p>}</div>
      {!totals.undecided && !totals.duplicate && <>
        <div className="ws-form"><label>Statement balance today (optional, ₹)<input type="number" step=".0001"
          value={closing} disabled={!!busy} onChange={e=>setClosing(e.target.value)}/></label></div>
        {closing && <p role="status" className={diff||!validClosing?"rp-amber":"positive"}>{!validClosing?"Check the balance.":
          diff ? "Projected cash minus statement balance is "+money(decimal(diff))+". Check missing or duplicate entries.":"Projected balance matches the statement."}</p>}
      </>}
      {totals.skipped===review.rows.length ? <p>{excluded.size?"Nothing to post. All rows were excluded or already recorded.":Object.values(decisions).includes(-1)?"Nothing to post. Skipped references may appear again.":"All rows are already reconciled."}</p> : <div className="ws-actions">
        <ProgressButton busy={busy==="confirm"} pending="Importing…" disabled={!!busy || !selected || !!totals.undecided ||
          totals.duplicate || !!(closing && (!validClosing || diff))} onClick={()=>submit(true)}>Confirm reconciliation</ProgressButton>
        <small className="ws-help">Saves new entries and links in one operation. No automatic balance corrections.</small>
      </div>}
    </section>}
  </div>;
}
