import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, Inbox } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import { suggestEmail } from "../lib/emailSuggestion";
import { ProgressButton } from "./MotionControls";
import "./AccountSecurity.css";

const screens={
  login:["Sign in to your workspace","Sign in"],
  register:["Create your business workspace","Create workspace"],
  verify:["Verify your email","Verify and continue"],
  factor:["Two-factor sign-in","Continue"],
  forgot:["Recover your account","Send reset code"],
  reset:["Choose a new password","Reset password"],
};
type Screen=keyof typeof screens;
type Props={opening:boolean; onBack:()=>void; signedIn:(token:string)=>void; notice:string; errorMessage:(e:unknown)=>string};

export function FactorInput({optional=false}:{optional?:boolean}){
  return <label>Authenticator or recovery code{optional?" (if enabled)":""}
    <input name="factor_code" required={!optional} maxLength={32} autoComplete="one-time-code"
      placeholder="6 digits or a recovery code" spellCheck={false}/></label>;
}

export function NewPassword(){
  return <>
    <label>New password<input type="password" name="new_password" minLength={12} maxLength={128}
      autoComplete="new-password" required placeholder="At least 12 characters"/></label>
    <label>Confirm new password<input type="password" name="repeat" autoComplete="new-password" required/></label>
  </>;
}

export default function AuthEntry({opening,onBack,signedIn,notice,errorMessage}:Props){
  const [screen,change]=useState<Screen>("login");
  const [email,setEmail]=useState("");
  const [dismissed,setDismissed]=useState("");
  const suggestion=email===dismissed ? undefined : suggestEmail(email);
  function editEmail(value:string){
    setEmail(value);setDismissed("");fail("");
  }
  const [busy,wait]=useState(false);
  const [error,fail]=useState("");
  const [message,inform]=useState(notice);
  const password=useRef("");
  const [localMail,setLocalMail]=useState(false);
  const [remaining,setRemaining]=useState(0);
  const [deadline,setDeadline]=useState(0);
  const [otp,setOtp]=useState("");
  useEffect(()=>{
    if (!deadline) return;
    const timer=window.setInterval(()=>{
      const seconds=Math.max(0, Math.ceil((deadline-Date.now())/1000));
      setRemaining(seconds);
      if(!seconds) window.clearInterval(timer);
    },500);
    return ()=>window.clearInterval(timer);
  },[deadline]);
  function delivery(local:boolean){
    setLocalMail(local);
    setDeadline(Date.now()+60000);
    setRemaining(60);
    setOtp("");
  }
  const api=workspaceClient("");
  function go(next:Screen,text=""){
    if(next!=="verify" && next!=="factor") password.current="";
    if(next!=="verify" && next!=="reset"){setDeadline(0);setOtp("");}
    change(next); fail(""); inform(text);setDismissed("");
  }
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if (suggestion && (screen==="register" || screen==="forgot")){
      fail("Check the suggested email address or choose Keep mine to continue.");
      return;
    }
    const form=Object.fromEntries(new FormData(e.currentTarget)) as Record<string,string>;
    if(form.new_password && form.new_password!==form.repeat){fail("The passwords don’t match.");return;}
    delete form.repeat;
    wait(true); fail(""); inform("");
    try {
      if(screen==="forgot"){
        const result=await api.post("/auth/forgot-password",{email});
        delivery(result.headers["x-arthora-mail"]==="local");
        go("reset"); return;
      }
      if(screen==="reset"){
        await api.post("/auth/reset-password",{...form,email});
        go("login","Password reset. Sign in again on each device."); return;
      }
      if(screen==="login" || screen==="register") password.current=form.password;
      const {data,headers}=await api.post(screen==="register"?"/auth/register":"/auth/login",
        {...form,email,password:password.current});
      if(data.step==="verify") delivery(headers["x-arthora-mail"]==="local");
      if(data.step==="verify" || data.step==="factor"){go(data.step);return;}
      if(!data.access_token) throw new Error("Missing session");
      password.current="";
      signedIn(data.access_token);
    } catch(err){fail(errorMessage(err));}finally{wait(false);}
  }
  async function resend(){
    if(busy || remaining>0) return;
    wait(true); fail(""); inform("");
    try {
      if(screen==="reset") await api.post("/auth/forgot-password",{email});
      else {
        const {data}=await api.post("/auth/login",{email,password:password.current});
        if(data.access_token){signedIn(data.access_token);return;}
        if(data.step==="factor"){go("factor");return;}
      }
      delivery(localMail);
      inform("Use the newest message. Earlier links and codes expire when replaced.");
    }catch(err){fail(errorMessage(err));}finally{wait(false);}
  }
  const code=screen==="verify" || screen==="reset";
  return <main className="ws-auth">
    <section className="ws-auth-card">
      <div className="ws-mark"><img src="/arthora.svg" alt=""/> ARTHORA</div>
      <h1>{opening?"Opening workspace":screens[screen][0]}</h1>
      {!opening && <>
        {code?<div className="mail-guidance">
          <p>{screen==="reset"?"If an account exists, check":"Check"} {localMail?"the local inbox for ":"your inbox at "}
            <b>{email}</b>. Use the link or enter the 8-digit code within 10 minutes.</p>
          {localMail && <aside className="mail-local">
            <strong><Inbox size={17}/> Local testing</strong>
            <span>In File Explorer, open <b>backend → .auth-local → inbox.html</b>.
            Bookmark it in this browser for future codes. No email leaves your computer.</span>
          </aside>}
          {!localMail && <small>Check spam if it hasn’t arrived. Use the same browser for a verification link.</small>}
          {screen==="verify" && <small>Tried this address before? Sign in with your original password to resume. Repeating sign-up with a different password won’t send a code.</small>}
        </div>:
          <p>{screen==="factor"?"Open your authenticator app. Each code works once. If you just used one, wait for the next code.":
            screen==="forgot"?"Enter the email address you use for Arthora.":"Manage cash, upcoming payments and business decisions in one place."}</p>}
        {message && <p role="status">{message}</p>}
        {error && <div className="ws-alert" role="alert">{error}</div>}
        <form className="ws-form" key={screen} onSubmit={submit}>
          {!code && screen!=="factor" && <label>Email address<input name="email" type="email" value={email} readOnly={busy}
            onChange={e=>editEmail(e.target.value)} autoComplete="email" autoCapitalize="none"
            spellCheck={false} required maxLength={255}/></label>}
          {!code && screen!=="factor" && suggestion && <aside className="email-suggestion" aria-live="polite">
            <span>Did you mean <strong>{suggestion}</strong>?</span>
            <div>
              <button type="button" className="ws-secondary" disabled={busy} onClick={()=>editEmail(suggestion)}>Use suggestion</button>
              <button type="button" className="ws-link" disabled={busy} onClick={()=>{setDismissed(email);fail("");}}>Keep mine</button>
            </div>
          </aside>}
          {(screen==="register" || screen==="login") && <label>Password<input name="password" type="password"
            placeholder={screen==="register"?"At least 12 characters":""} autoComplete={screen==="login"?"current-password":"new-password"}
            minLength={12} maxLength={128} required/></label>}
          {screen==="register" && <>
            <label>Full name<input name="full_name" maxLength={100} required/></label>
            <label>Business name<input name="organization_name" maxLength={150} required/></label>
            <small className="ws-help">Your workspace opens after verification. Finish signing up within 7 days.</small>
          </>}
          {code && <label>Email code<input name="email_code" className="auth-otp" inputMode="numeric" pattern="[0-9]{8}"
            autoComplete="one-time-code" value={otp} maxLength={8} required
            placeholder="00000000" onChange={e=>setOtp(e.target.value.replace(/[^0-9]/g,"").slice(0,8))}
            onPaste={e=>{
              const digits=e.clipboardData.getData("text").replace(/[\s-]/g,"");
              if(/^[0-9]{8}$/.test(digits)){e.preventDefault();setOtp(digits);}
            }}/></label>}
          {screen==="reset" && <><NewPassword/><FactorInput optional/></>}
          {screen==="factor" && <FactorInput/>}
          <ProgressButton busy={busy} pending="Checking…">{screens[screen][1]} <ArrowRight size={16}/></ProgressButton>
        </form>
        {code && <button className="ws-link" onClick={resend} disabled={busy || remaining>0}>
          {remaining>0 ? `Resend available in ${remaining}s` : "Resend email code"}</button>}
        {screen==="login" && <button className="ws-link" onClick={()=>go("forgot")} disabled={busy}>Forgot password?</button>}
        <button className="ws-link" disabled={busy} onClick={()=>go(screen==="login"?"register":"login")}>
          {screen==="login"?"New business? Create an account":"Back to sign in"}</button>
      </>}
      <button className="ws-link" disabled={busy} onClick={onBack}>← Back to Arthora home</button>
    </section>
  </main>;
}
