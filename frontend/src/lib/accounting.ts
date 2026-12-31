// The API returns fixed-point strings. Use the ledger's four decimal places
// throughout statement reconciliation and filtered totals.
export function units(value:string) {
  const [whole, part=""] = value.replace(/^-/, "").split(".");
  return BigInt(whole + part.padEnd(4, "0")) * (value.startsWith("-") ? -1n : 1n);
}
export function decimal(n:bigint) {
  const digits = (n<0n ? -n : n).toString().padStart(5,"0");
  return (n<0n ? "-" : "") + digits.slice(0,-4) + "." + digits.slice(-4);
}
export function money(value:string) {
  const [whole, part] = decimal(units(value)).split(".");
  return (whole.startsWith("-") ? "−" : "") + "₹" + BigInt(whole.replace("-","")).toLocaleString("en-IN") +
    "." + part.slice(0,2) + part.slice(2).replace(/0+$/,"");
}

export function csvText(rows:(string|number)[][]) {
  return "\uFEFF" + rows.map(row => row.map(cell => {
    if (typeof cell === "number") return String(cell);
    const protect = /^\s*[=+@-]/u.test(cell) && !/^-\d+(\.\d+)?$/.test(cell);
    return '"' + (protect ? "'" : "") + cell.replaceAll('"','""') + '"';
  }).join(",")).join("\r\n") + "\r\n";
}
export function download(name:string, rows:(string|number)[][]) {
  const url = URL.createObjectURL(new Blob([csvText(rows)], {type:"text/csv;charset=utf-8"}));
  const a = document.createElement("a");
  a.href=url;
  a.download="Arthora-"+name+".csv";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url), 1000);
}

export type StatementRow = {
  edited?:string[]; line:number; date:string; reference:string; amount:string; category:string; description:string;
  status:"new"|"known"|"review"|"conflict"|"excluded"; group?:string; transaction_id?:number;
  original_reference?:string;
  conflict?:"reference"|"changed"|"unavailable";
  recorded?:{id:number;date:string;amount:string;account_id:number}|null;
};

export function restoreReferences(edits:Record<number,Record<string,string>>,lines:number[]){
  const next={...edits};
  for(const line of lines){
    const values={...next[line]};
    delete values.reference;
    if(Object.keys(values).length) next[line]=values;
    else delete next[line];
  }
  return next;
}

export function reviewTotals(rows: StatementRow[], decisions:Record<number,number>, balance:string) {
  let additions=0, matched=0, skipped=0, undecided=0, net=0n;
  const selected=new Set<number>();
  for(const row of rows) {
    if(row.status==="known" || row.status==="excluded") {skipped++;continue;}
    if(row.status==="conflict") {undecided++;continue;}
    if(row.status==="review"){
      const choice=decisions[row.line];
      if(choice==null){undecided++;continue;}
      if(choice===-1){skipped++;continue;}
      if(choice>0){matched++;selected.add(choice);continue;}
    }
    additions++;
    net+=units(row.amount);
  }
  return {additions,matched,skipped,undecided,duplicate:selected.size!==matched,
    net:decimal(net),after:decimal(units(balance)+net)};
}

export const statementLabels:Record<string,string>={date:"Date",reference:"Unique reference",amount:"Signed amount",
  credit:"Credit / money in",debit:"Debit / money out",description:"Description (optional)",category:"Category (optional)"};

// Changing the sign convention invalidates amount corrections only.
export function keepNonMoneyEdits(edits:Record<number,Record<string,string>>) {
  const result:typeof edits={};
  for(const [line,changes] of Object.entries(edits)){
    const kept=Object.fromEntries(Object.entries(changes).filter(([k])=>!["amount","debit","credit"].includes(k)));
    if(Object.keys(kept).length) result[Number(line)]=kept;
  }
  return result;
}

export function missingStatementFields(fields:string[],rows:{line:number}[],edits:Record<number,Record<string,string>>) {
  return fields.filter(field=>{
    if(field==="debit" || field==="credit") return !rows.some(r=>field in (edits[r.line]??{}));
    return !rows.length || rows.some(r=>!edits[r.line]?.[field]?.trim());
  });
}

// Business dates are calendar days in India, independent of the browser's timezone.
export function statementStart(today:string,days:number,opening:string){
  const d=new Date(today+"T00:00:00Z");
  d.setUTCDate(d.getUTCDate()-days+1);
  const start=d.toISOString().slice(0,10);
  return opening>start?opening:start;
}

export function statementPeriodIssue(start:string,end:string,today:string,opening:string){
  if(!start || !end) return "Choose both dates.";
  if(start<opening) return "Start on or after the account opening date.";
  if(start>end) return "The end date must be on or after the start date.";
  if(end>today) return "Choose an end date through today.";
  if(start<statementStart(end,31,"")) return "Choose up to 31 days including both dates.";
  return "";
}
