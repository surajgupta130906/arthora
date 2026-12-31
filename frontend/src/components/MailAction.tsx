import { useEffect, useRef, useState, type FormEvent } from "react";
import axios from "axios";
import { CircleCheck, KeyRound, MailCheck } from "lucide-react";
import { workspaceClient } from "../services/workspaceApi";
import { FactorInput, NewPassword } from "./AuthEntry";
import { ProgressButton } from "./MotionControls";

function message(error: unknown) {
  const detail = axios.isAxiosError(error) && error.response?.data?.detail;
  return typeof detail === "string" ? detail : "Couldn’t use this link. Check your connection or request a new email.";
}

export default function MailAction({verify, token, onDone}: {
  verify: boolean; token: string; onDone: () => void;
}) {
  const [busy, setBusy] = useState(verify);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(false);
  useEffect(() => {
    if (!verify || started.current) return;
    started.current = true;
    workspaceClient("").post("/auth/verify-link", {token})
      .then(() => setSuccess(true))
      .catch(err => setError(message(err)))
      .finally(() => setBusy(false));
  }, [verify, token]);

  async function reset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const {new_password, repeat, factor_code} = Object.fromEntries(new FormData(event.currentTarget));
    if (new_password !== repeat) {
      setError("The passwords don’t match.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await workspaceClient("").post("/auth/reset-link", {token, new_password, factor_code});
      setSuccess(true);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  const title = success ? (verify ? "Email verified" : "Password reset")
    : verify ? (busy ? "Verifying your email…" : "Check your link") : "Choose a new password";
  const Icon = success ? CircleCheck : verify ? MailCheck : KeyRound;
  return <div className={`application ${localStorage.getItem("theme") === "light" ? "light" : "dark"}`}>
    <main className="ws-auth">
      <section className="ws-auth-card">
        <div className="ws-mark"><img src="/arthora.svg" alt=""/> ARTHORA</div>
        <Icon size={32} aria-hidden color="var(--accent-text)"/>
        <h1>{title}</h1>
        {error && <div role="alert" className="ws-alert">{error}</div>}
        {success && <p role="status">{verify ? "Your email is confirmed. Sign in to open your workspace."
          : "All sessions have been signed out. Use your new password to sign in."}</p>}
        {!verify && !success && <>
          <p>This link expires in 10 minutes. Changing your password signs you out on all devices.</p>
          <form className="ws-form" onSubmit={reset}>
            <NewPassword/><FactorInput optional/>
            <ProgressButton busy={busy} pending="Saving…">Reset password</ProgressButton>
          </form>
        </>}
        <button className={success ? "ws-primary" : "ws-link"} disabled={busy} onClick={onDone}>
          {success ? "Continue to Arthora" : "Back to sign in"}
        </button>
      </section>
    </main>
  </div>;
}
