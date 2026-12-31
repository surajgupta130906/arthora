import { useState, type FormEvent } from "react";
import { KeyRound, Monitor, ShieldCheck, History } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import { useReport } from "../lib/useReport";
import { FactorInput, NewPassword } from "./AuthEntry";
import { ProgressButton } from "./MotionControls";

type Summary={
  verified:string; verification_channel:"local"|"smtp"; two_factor:boolean; remaining:number;
  sessions:{id:number;device:string;created:string|null;expires:string;current:boolean}[];
  events:{id:number;action:string;device:string;at:string}[];
};
type Mode="password"|"setup"|"enable"|"disable";
const actions={password:"Change password",setup:"Set up authenticator",enable:"Enable two-factor authentication",disable:"Disable two-factor authentication"};
const time=(s:string)=>new Date(s).toLocaleString("en-IN",{dateStyle:"medium", timeStyle:"short"});
type Props={token:string;active:boolean;end:()=>void;errorMessage:(e:unknown)=>string};

export default function AccountSecurity({token,active,end,errorMessage}:Props){
  const [version,refresh]=useState(1);
  const result=useReport<Summary>(token,"/auth/security",version,active?1:0);
  const data=result?.data;
  const [mode,open]=useState<Mode>();
  const [setup,setSetup]=useState<{secret:string;qr:string}>();
  const [codes,save]=useState<string[]>([]);
  const [busy,wait]=useState(false);
  const [error,fail]=useState("");
  const [notice,inform]=useState("");
  const api=workspaceClient(token);
  function select(value?:Mode){
    open(value);fail("");inform("");setSetup(undefined);
  }
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(!mode || busy)return;
    const form=Object.fromEntries(new FormData(e.currentTarget)) as Record<string,string>;
    if(form.new_password && form.new_password!==form.repeat){fail("The passwords don’t match.");return;}
    delete form.repeat;
    wait(true);fail("");
    try {
      if(mode==="password"){
        await api.post("/auth/change-password",form);
        end();return;
      }
      const {data}=await api.post("/auth/factor/"+mode,form);
      if(mode==="setup"){setSetup(data);open("enable");return;}
      if(mode==="enable")save(data.codes);
      select();inform("Two-factor authentication "+(mode==="enable"?"enabled":"disabled")+". Other devices have been signed out.");
      refresh(v=>v+1);
    }catch(err){fail(errorMessage(err));}finally{wait(false);}
  }
  async function revoke(id:string|number){
    wait(true);fail("");inform("");
    try{
      await api.delete("/auth/sessions/"+id);
      inform("Session access revoked.");refresh(v=>v+1);
    }catch(err){fail(errorMessage(err));}finally{wait(false);}
  }
  return <section className="panel ws-card auth-security">
    <div className="ins-tools">
      <h2><ShieldCheck size={20}/> Account security</h2>
      <button className="ws-link" disabled={busy} onClick={()=>refresh(v=>v+1)}>Refresh security</button>
    </div>
    {error && <div role="alert" className="ws-alert">{error}</div>}
    {notice && <p role="status" className="ws-notice">{notice}</p>}
    {!!codes.length && <div className="security-box">
      <h3>Save your recovery codes</h3>
      <p>Store these somewhere private before leaving. Each code works once and this list is shown only now.</p>
      <div className="recovery-list">{codes.map(c=><code key={c}>{c}</code>)}</div>
      <button className="ws-secondary" onClick={()=>save([])}>I’ve saved my codes</button>
    </div>}
    {!result?<p role="status">Loading security details…</p>:!data?<p role="alert">Security details unavailable. Refresh to retry.</p>:<>
      {data.verification_channel==="smtp" ?
        <p className="positive">Email verified · {time(data.verified)}</p> :
        <div className="mail-local"><strong>Local test verification · {time(data.verified)}</strong>
          <span>Confirmed in the development inbox. Real email verification is still required in SMTP mode.</span>
        </div>}
      <div className="security-options">
        <div className="security-box"><h3><KeyRound size={17}/> Password</h3>
          <p>Changing your password signs you out on every device.</p>
          <button className="ws-link" disabled={busy||!!codes.length} onClick={()=>select("password")}>Change password</button>
        </div>
        <div className="security-box"><h3>Two-factor authentication · {data.two_factor?"On":"Off"}</h3>
          <p>{data.two_factor?data.remaining+" single-use recovery codes remaining.":"Use a code from an authenticator app when you sign in."}</p>
          <button className="ws-link" disabled={busy||!!codes.length} onClick={()=>select(data.two_factor?"disable":"setup")}>
            {data.two_factor?"Manage two-factor authentication":"Set up authenticator"}</button>
        </div>
      </div>
      {mode && <form className="ws-form security-box" key={mode} onSubmit={submit}>
        <h3>{actions[mode]}</h3>
        {setup && <>
          <p>Scan with your authenticator app or enter the setup key manually. Confirm within 10 minutes.</p>
          <img className="auth-qr" src={setup.qr} alt="Arthora authenticator QR code"/>
          <details><summary>Show setup key</summary><code>{setup.secret}</code></details>
        </>}
        <label>Current password<input type="password" name="password" required minLength={12} maxLength={128} autoComplete="current-password"/></label>
        {mode==="password" && <NewPassword/>}
        {mode==="enable"?<label>Authenticator code<input name="factor_code" required autoComplete="one-time-code"
          pattern="[0-9]{6}" inputMode="numeric" maxLength={6}/></label>:data.two_factor && <FactorInput/>}
        <div className="ws-actions">
          <ProgressButton busy={busy} pending="Checking…">{mode==="setup"?"Generate QR code":mode==="password"?"Save new password":actions[mode]}</ProgressButton>
          <button type="button" className="ws-link" disabled={busy} onClick={()=>select()}>Cancel</button>
        </div>
      </form>}
      <div className="ins-tools"><h3><Monitor size={18}/> Active sessions ({data.sessions.length})</h3>
        {data.sessions.length>1 && <button className="ws-link" disabled={busy} onClick={()=>revoke("others")}>Sign out other devices</button>}
      </div>
      {data.sessions.map(s=><div className="security-row" key={s.id}>
        <div><b>{s.device} · #{s.id}</b>
          <small>{s.created && "Signed in "+time(s.created)+" · "}Expires {time(s.expires)}</small></div>
        {s.current?<span className="positive">This session</span>:<button className="ws-link" disabled={busy}
          onClick={()=>revoke(s.id)}>Sign out session #{s.id}</button>}
      </div>)}
      <details>
        <summary><History size={16}/> Recent security activity</summary>
        {data.events.map(e=><div key={e.id} className="security-row"><b>{e.action}</b>
          <small>{e.device} · {time(e.at)}</small></div>)}
      </details>
    </>}
  </section>;
}
