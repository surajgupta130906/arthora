import { useEffect, useRef, useState } from "react";
import axios from "axios";
import { Clock3, RefreshCw } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import { formatDate } from "../lib/format";

const problems = {
  access:"Access failed. Ask the operator to check Zoho read access.",
  timeout:"Zoho took too long. Try a shorter period.",
  provider_error:"The provider response could not be verified. Check again later.",
  rate_limit:"Zoho reached its request limit. Wait until the next check.",
  review_range:"Some entries need manual review. Try a shorter range or a CSV.",
  disconnected:"Access or the account mapping changed. Checks have been paused.",
};

type Run = {
  at:string; source:"manual"|"worker"; start?:string; end:string;
  outcome:"ok"|keyof typeof problems;
  new:number; review:number; conflict:number; known:number;
};
type Prefs = {hours:number; days:number};
type Monitor = Prefs & {
  next_at:string|null; last_success:string|null; running:boolean;
  failures:number; overdue:boolean; remapped:boolean; recent:Run[];
};
type Props = {
  token:string; path:string; active:boolean; busy:boolean;
  applyDates:(start:string,end:string)=>void;
};

function time(value:string|null){
  return value?new Date(value).toLocaleString("en-IN",{
    timeZone:"Asia/Kolkata",day:"numeric",month:"short",hour:"numeric",minute:"2-digit",
  })+" IST":"None yet";
}

export default function ZohoMonitor({token,path,active,busy,applyDates}:Props){
  const [state,show]=useState<Monitor>();
  const [draft,edit]=useState<Prefs>();
  const [error,fail]=useState("");
  const [actionError,report]=useState("");
  const [pending,setPending]=useState("");
  const [refresh,reload]=useState(0);
  const sequence=useRef(0);

  useEffect(()=>{
    if(!active || pending) return;
    const controller=new AbortController();
    async function read(){
      const seq=++sequence.current;
      try {
        const {data}=await workspaceClient(token).get<Monitor>(path,{signal:controller.signal});
        if(!controller.signal.aborted && seq===sequence.current){show(data);fail("");}
      } catch(err){
        if(controller.signal.aborted || seq!==sequence.current) return;
        show(undefined);
        fail(axios.isAxiosError(err) && err.response?.status===503?
          "Install the 6.4 database update to enable schedules. Manual preview is still available.":
          "Couldn’t load scheduled checks. Refresh to retry.");
      }
    }
    void read();
    const timer=window.setInterval(()=>{if(!document.hidden) void read();},60000);
    return ()=>{controller.abort();window.clearInterval(timer);};
  },[active,token,path,pending,refresh]);

  async function save(prefs?:Prefs){
    if(busy || pending) return;
    ++sequence.current;
    setPending(prefs?"save":"check"); report("");
    try {
      const api=workspaceClient(token);
      const {data}=prefs?await api.put<Monitor>(path,prefs):await api.post<Monitor>(path+"/check");
      show(data); edit(undefined);
    } catch(err){
      const message=axios.isAxiosError(err)?err.response?.data?.detail:null;
      report(typeof message==="string"?message:"Couldn’t verify the check. Refresh the status before retrying.");
    } finally { setPending(""); }
  }

  const latest=state?.recent[0];
  const locked=busy || !!pending;
  const current=draft??state;
  const dirty=!!current && (current.hours!==state?.hours || current.days!==state?.days);
  const enabled=!!state?.hours;
  return <section className="zoho-monitor" aria-label="Scheduled Zoho checks">
    <div className="ins-tools">
      <h3><Clock3 size={17}/> Scheduled checks</h3>
      <button className="ws-link" disabled={locked} onClick={()=>{report("");reload(n=>n+1);}}>
        <RefreshCw size={14}/> Refresh status
      </button>
    </div>
    {actionError && <p role="alert" className="rp-amber">{actionError}</p>}
    {error && <p role="alert" className="rp-amber">{error}</p>}
    {(!state || !current) ? !error && <p role="status">Loading schedule…</p> : <>
      <p className="ws-help">Checks only count entries. Preview and confirm to change your balance.</p>
      <div className="ws-form monitor-settings">
        <label>Check frequency<select disabled={locked} value={current.hours}
          onChange={e=>edit({days:current.days,hours:Number(e.target.value)})}>
          <option value={0}>Off</option><option value={1}>Hourly</option>
          <option value={6}>Every 6 hours</option><option value={24}>Daily</option>
        </select></label>
        <label>Check period<select disabled={locked || !current.hours} value={current.days}
          onChange={e=>edit({hours:current.hours,days:Number(e.target.value)})}>
          {[1,7,14,30].map(n=><option key={n} value={n}>{n===1?"Today":"Last "+n+" days"}</option>)}
        </select></label>
        {dirty && <button className="ws-secondary" disabled={locked} onClick={()=>save({hours:current.hours,days:current.days})}>
          {pending==="save"?"Saving…":current.hours?"Save schedule":"Pause checks"}</button>}
        {enabled && !dirty && <button className="ws-secondary" disabled={locked||state.running} onClick={()=>save()}>
          {pending==="check"||state.running?"Checking…":"Check now"}</button>}
      </div>
      <div className="monitor-times" role="status">
        <span>Schedule<b>{!enabled?"Off":state.running?"Running":state.overdue?"Overdue":state.hours===24?"Daily":state.hours===1?"Hourly":"Every 6 hours"}</b></span>
        <span>Last successful check<b>{time(state.last_success)}</b></span>
        <span>Next check<b>{!enabled?"Paused":state.running?"After this run":time(state.next_at)}</b></span>
      </div>
      {state.remapped && <p className="rp-amber">The provider account changed. Save a new schedule to resume.</p>}
      {(enabled || !!current.hours) && <p className={state.overdue?"rp-amber":"ws-help"}>
        {state.overdue?"Check overdue. Verify that the Zoho worker is running.":"Automatic checks require the Zoho worker. The first check is due as soon as you enable it."}</p>}
      {latest && <div className="monitor-summary">
        <b>Last check · {time(latest.at)}</b>
        {latest.outcome==="ok"?<p>{latest.new} new · {latest.review} possible matches · {latest.conflict} conflicts · {latest.known} already recorded</p>:
          <p className="rp-amber">{problems[latest.outcome]} · Consecutive failures {state.failures}</p>}
        {latest.start && <div className="ws-actions">
          <small>{formatDate(latest.start)} – {formatDate(latest.end)}</small>
          <button className="ws-link" disabled={locked} onClick={()=>applyDates(latest.start!,latest.end)}>Use these dates for preview</button>
        </div>}
      </div>}
      {state.recent.length>1 && <details>
        <summary>Recent checks ({state.recent.length})</summary>
        {state.recent.map((r,i)=><div className="report-row" key={i}>
          <span>{time(r.at)} · {r.source==="worker"?"Scheduled":"Manual"}</span>
          <span>{r.outcome==="ok"?r.new+" new · "+r.review+" possible matches · "+r.conflict+" conflicts":problems[r.outcome]}</span>
        </div>)}
      </details>}
    </>}
  </section>;
}
