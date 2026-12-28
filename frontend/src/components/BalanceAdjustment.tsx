import { useState } from "react";
import { Equal, Minus, Plus } from "lucide-react";
import { adjustmentPreview, formatBalance, type AdjustmentMode } from "../lib/balanceAdjustment";

const modes = [
  { value: "set", label: "Set balance", icon: Equal },
  { value: "add", label: "Add money", icon: Plus },
  { value: "subtract", label: "Subtract money", icon: Minus },
] as const;

export default function BalanceAdjustment({ name, current, stale, busy, onCancel, onSave }: {
  name: string; current: string; stale: boolean; busy: boolean;
  onCancel: () => void; onSave: (mode: AdjustmentMode, amount: string, reason: string) => void;
}) {
  const [mode, setMode] = useState<AdjustmentMode>("set");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const preview = adjustmentPreview(current, mode, value);
  const before = adjustmentPreview(current, "set", current)?.before;
  return <section className="panel ws-card adjust-balance">
    <h2>Adjust balance · {name}</h2>
    <p className="ws-help">Correct today’s recorded balance. Your opening balance stays unchanged. Use Transactions for actual income or spending.</p>
    {stale && <p role="alert" className="ws-alert">This account changed. Close this form and reopen it to review the latest balance.</p>}
    <form onSubmit={event => {
      event.preventDefault();
      if (preview?.change && !busy && !stale) onSave(mode, value, reason.trim());
    }}>
      <div className="ws-actions" role="group" aria-label="Adjustment type">
        {modes.map(({value: choice, label, icon: Icon}) =>
          <button key={choice} type="button" disabled={busy} aria-pressed={mode === choice}
            className={mode === choice ? "ws-primary" : "ws-secondary"}
            onClick={() => { if (mode !== choice) { setMode(choice); setValue(""); } }}>
            <Icon size={16}/>{label}
          </button>)}
      </div>
      <div className="ws-form">
        <label>{mode === "set" ? "New current balance" : mode === "add" ? "Amount to add" : "Amount to subtract"} (₹)
          <input name="adjustment" type="number" step="0.0001" required disabled={busy || stale}
            min={mode === "set" ? undefined : "0.0001"} placeholder="0.00"
            value={value} onChange={event => setValue(event.target.value)}/>
        </label>
        <label>Reason (optional)
          <input name="reason" value={reason} onChange={event => setReason(event.target.value)}
            placeholder="e.g. Cash count correction" disabled={busy || stale} maxLength={300}/>
        </label>
      </div>
      <div className="ws-metrics" aria-live="polite">
        <div className="ws-metric"><small>Current balance</small>
          <strong>{before == null ? "—" : formatBalance(before)}</strong></div>
        <div className="ws-metric"><small>Change</small>
          <strong>{preview ? (preview.change > 0n ? "+" : "") + formatBalance(preview.change) : "—"}</strong></div>
        <div className="ws-metric"><small>Balance after adjustment</small>
          <strong className={preview && preview.after < 0n ? "negative" : ""}>{preview ? formatBalance(preview.after) : "—"}</strong></div>
      </div>
      {preview?.change === 0n && <p className="ws-help">This is already the current balance.</p>}
      {preview && preview.after < 0n && <p className="ws-alert">This will leave a negative balance.</p>}
      <p className="ws-help">A correction will appear in Transactions and update forecasts. No money moves at your bank.</p>
      <div className="ws-actions">
        <button className="ws-primary" disabled={busy || stale || !preview?.change}>{busy ? "Saving…" : "Save adjustment"}</button>
        <button type="button" className="ws-secondary" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  </section>;
}
