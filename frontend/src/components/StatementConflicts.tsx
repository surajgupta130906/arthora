import { AlertCircle, RotateCcw } from "lucide-react";
import { money, type StatementRow } from "../lib/accounting";
import { formatDate } from "../lib/format";

type Props = {
  rows:StatementRow[]; excluded:Set<number>; busy:boolean; dirty:boolean;
  restore:(lines:number[])=>void; toggle:(line:number)=>void; view:(id:number)=>void;
};

export default function StatementConflicts({rows,excluded,busy,dirty,restore,toggle,view}:Props){
  const changed=rows.filter(r=>r.conflict==="reference").map(r=>r.line);
  const unresolved=rows.length-excluded.size;
  return <section className="import-conflicts" aria-label="Reference conflicts">
    <div className="ins-tools">
      <h3><AlertCircle size={18}/>{unresolved?unresolved+" to resolve":"All conflicts set aside"} · {excluded.size} excluded</h3>
      {changed.length>1 && <button className="ws-link" disabled={busy} onClick={()=>restore(changed)}>
        Restore all {changed.length} original references</button>}
    </div>
    <p className="ws-help">These references were used before. Compare each row with the ledger. Excluding a row only leaves it out of this import. No ledger entry will be changed.</p>
    <div className="report-scroll" tabIndex={0} role="region" aria-label="Conflicting rows">
      {rows.map(r=><div key={r.line} className="conflict-item">
        <div>
          <b>Row {r.line} · {r.reference}</b>
          <small>{r.conflict==="reference"?"Original reference "+r.original_reference+" is already recorded.":
            r.conflict==="unavailable"?"The reference is reserved. Its original entry is unavailable.":
            "The date, amount or account differs from the ledger."}</small>
          <small>Preview · {money(r.amount)} · {formatDate(r.date)}</small>
          {r.recorded && <small>Ledger · {money(r.recorded.amount)} · {formatDate(r.recorded.date)} · Account #{r.recorded.account_id}</small>}
        </div>
        <div className="conflict-actions">
          {r.recorded && <button className="ws-link" disabled={busy} onClick={()=>view(r.recorded!.id)}>View transaction #{r.recorded.id} →</button>}
          {r.conflict==="reference" && <button className="ws-link" disabled={busy} onClick={()=>restore([r.line])}>
            <RotateCcw size={14}/> Restore original reference</button>}
          <button className="ws-secondary" disabled={busy} aria-pressed={excluded.has(r.line)} onClick={()=>toggle(r.line)}>
            {excluded.has(r.line)?"Undo exclusion":"Exclude row "+r.line}</button>
        </div>
      </div>)}
    </div>
    {(dirty || unresolved>0) && <p role="status" className="rp-amber">{unresolved?
      "Restore, correct or exclude the remaining rows, then preview again.":"Preview again to recalculate the balance without these rows."}</p>}
  </section>;
}
