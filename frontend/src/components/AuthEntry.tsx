import { useRef, useState, type FormEvent } from "react";
import { ArrowRight } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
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
  const [busy,wait]=useState(false);
  const [error,fail]=useState("");
  const [message,inform]=useState(notice);
  const password=useRef("");
  const api=workspaceClient("");
  function go(next:Screen,text=""){
    if(next!=="verify" && next!=="factor") password.current="";
    change(next); fail(""); inform(text);
  }
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    const form=Object.fromEntries(new FormData(e.currentTarget)) as Record<string,string>;
    if(form.new_password && form.new_password!==form.repeat){fail("The passwords don’t match.");return;}
    delete form.repeat;
    wait(true); fail(""); inform("");
    try {
      if(screen==="forgot"){
        await api.post("/auth/forgot-password",{email});
        go("reset"); return;
      }
      if(screen==="reset"){
        await api.post("/auth/reset-password",{...form,email});
        go("login","Password reset. Sign in again on each device."); return;
      }
      if(screen==="login" || screen==="register") password.current=form.password;
      const {data}=await api.post(screen==="register"?"/auth/register":"/auth/login",
        {...form,email,password:password.current});
      if(data.step==="verify" || data.step==="factor"){go(data.step);return;}
      if(!data.access_token) throw new Error("Missing session");
      password.current="";
      signedIn(data.access_token);
    } catch(err){fail(errorMessage(err));}finally{wait(false);}
  }
  async function resend(){
    wait(true); fail(""); inform("");
    try {
      if(screen==="reset") await api.post("/auth/forgot-password",{email});
      else {
        const {data}=await api.post("/auth/login",{email,password:password.current});
        if(data.access_token){signedIn(data.access_token);return;}
        if(data.step==="factor"){go("factor");return;}
      }
      inform("Check your latest email. A new code can be sent once a minute.");
    }catch(err){fail(errorMessage(err));}finally{wait(false);}
  }
  const code=screen==="verify" || screen==="reset";
  return <main className="ws-auth">
    <section className="ws-auth-card">
      <div className="ws-mark"><img src="/arthora.svg" alt=""/> ARTHORA</div>
      <h1>{opening?"Opening workspace":screens[screen][0]}</h1>
      {!opening && <>
        {code?<p>{screen==="reset"?"If an account exists, check":"Check"} <b>{email}</b> for an 8-digit code. It expires in 10 minutes.
          {screen==="verify" && " Already registered? Return to sign in."}</p>:
          <p>{screen==="factor"?"Open your authenticator app. Each code works once. If you just used one, wait for the next code.":
            screen==="forgot"?"Enter the email address you use for Arthora.":"Manage cash, upcoming payments and business decisions in one place."}</p>}
        {message && <p role="status">{message}</p>}
        {error && <div className="ws-alert" role="alert">{error}</div>}
        <form className="ws-form" key={screen} onSubmit={submit}>
          {!code && screen!=="factor" && <label>Email address<input name="email" type="email" value={email} readOnly={busy}
            onChange={e=>setEmail(e.target.value)} autoComplete="email" required maxLength={255}/></label>}
          {(screen==="register" || screen==="login") && <label>Password<input name="password" type="password"
            placeholder={screen==="register"?"At least 12 characters":""} autoComplete={screen==="login"?"current-password":"new-password"}
            minLength={12} maxLength={128} required/></label>}
          {screen==="register" && <>
            <label>Full name<input name="full_name" maxLength={100} required/></label>
            <label>Business name<input name="organization_name" maxLength={150} required/></label>
          </>}
          {code && <label>Email code<input name="email_code" className="auth-otp" inputMode="numeric" pattern="[0-9]{8}"
            autoComplete="one-time-code" maxLength={8} required/></label>}
          {screen==="reset" && <><NewPassword/><FactorInput optional/></>}
          {screen==="factor" && <FactorInput/>}
          <ProgressButton busy={busy} pending="Checking…">{screens[screen][1]} <ArrowRight size={16}/></ProgressButton>
        </form>
        {code && <button className="ws-link" onClick={resend} disabled={busy}>Resend email code</button>}
        {screen==="login" && <button className="ws-link" onClick={()=>go("forgot")} disabled={busy}>Forgot password?</button>}
        <button className="ws-link" disabled={busy} onClick={()=>go(screen==="login"?"register":"login")}>
          {screen==="login"?"New business? Create an account":"Back to sign in"}</button>
      </>}
      <button className="ws-link" disabled={busy} onClick={onBack}>← Back to Arthora home</button>
    </section>
  </main>;
}
