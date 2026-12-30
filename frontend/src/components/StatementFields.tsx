import { useId, useState } from "react";
import { PencilLine, RotateCcw } from "lucide-react";
import { statementLabels as labels } from "../lib/accounting";
import { useReport } from "../lib/useReport";

type SourceRow = {line:number; cells:string[]};
export type Changes = Record<number,Record<string,string>>;
type Catalog = {suggested:string[]; custom:string[]};
type Props = {
  token:string; base:string; revision:number; start:string; today:string; busy:boolean;
  columns:string[]; rows:SourceRow[]; mapping:Record<string,string>; missing:string[];
  edits:Changes; change:(edits:Changes, mapping?:Record<string,string>)=>void;
};
const fieldName=(key:string)=>labels[key].split(" (")[0].toLowerCase();
const customLabel=(key:string)=>key==="reference"?"Custom reference (bank code)": "Custom "+fieldName(key);
const pageSize=8;

function inputValue(key:string,s:string){
  if(key!=="date") return s;
  const parts=/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(s);
  return parts?parts[3]+"-"+parts[2].padStart(2,"0")+"-"+parts[1].padStart(2,"0"):s;
}

export default function StatementFields(props:Props){
  const {columns,rows,mapping,busy,missing,edits,change}=props;
  const [active,edit]=useState("");
  // This choice must never collide with a real CSV header.
  let custom="__custom__";
  while(columns.includes(custom)) custom+="_";
  const used=Object.values(mapping);
  function clear(key:string,header:string){
    const next={...edits};
    for(const [line,values] of Object.entries(edits)){
      const remaining={...values};
      delete remaining[key];
      if(Object.keys(remaining).length) next[Number(line)]=remaining;
      else delete next[Number(line)];
    }
    change(next,{...mapping,[key]:header});
    if(active===key) edit("");
  }
  return <>
    <p className="ws-help">Choose a CSV column or select Custom to edit values. Each bank reference must identify one transaction. The original file stays unchanged.</p>
    <div className="ws-form statement-fields">
      {Object.keys(mapping).map(key=>{
        const count=Object.values(edits).filter(row=>key in row).length;
        return <div key={key}>
          <label>{labels[key]}<select disabled={busy} value={active===key||count?custom:mapping[key]}
            aria-invalid={missing.includes(key)} onChange={e=>{
              const value=e.target.value;
              if(value===custom) edit(key);
              else clear(key,value);
            }}>
            <option value="">Choose column</option>
            {!!rows.length && <option value={custom}>{customLabel(key)}{count?" · "+count:""}</option>}
            {columns.map(h=><option key={h} value={h} disabled={mapping[key]!==h && used.includes(h)}>{h}</option>)}
          </select></label>
          {!!rows.length && <button type="button" className="ws-link" disabled={busy} aria-expanded={active===key}
            aria-label={"Edit "+fieldName(key)+" values"} onClick={()=>edit(active===key?"":key)}>
            <PencilLine size={14}/>{active===key?"Close editor":count?"Review edits":"Edit values"}
          </button>}
        </div>;
      })}
    </div>
    {active && <ValueEditor key={active} {...props} field={active} close={()=>edit("")}
      restore={()=>clear(active,mapping[active])}/>}
  </>;
}

function ValueEditor({field,close,restore,rows,columns,mapping,edits,change,token,base,revision,start,today,busy}:
  Props & {field:string; close:()=>void; restore:()=>void}){
  const [page,setPage]=useState(0);
  const [bulk,setBulk]=useState("");
  const listId=useId();
  const category=field==="category";
  const date=field==="date";
  const money=["amount","debit","credit"].includes(field);
  const shared=date||category||field==="description";
  const income=useReport<Catalog>(token,base+"/categories?movement=inflow",revision,category?1:0);
  const expenses=useReport<Catalog>(token,base+"/categories?movement=outflow",revision,category?1:0);
  const names=new Set([income,expenses].flatMap(r=>r?.data?[...r.data.suggested,...r.data.custom]:[]));
  const source=columns.indexOf(mapping[field]);
  const ref=columns.indexOf(mapping.reference);
  const original=(r:SourceRow)=>r.cells[source]?.trim()??"";
  const dirty=rows.some(r=>edits[r.line]?.[field]!==undefined);
  const title=fieldName(field);
  const attrs={
    disabled:busy, type:date?"date":"text", min:date?start:undefined, max:date?today:undefined,
    list:category?listId:undefined, maxLength:category?100:field==="reference"?150:500,
    placeholder:category?"Choose or type a category":field==="amount"?"+ received / − spent":undefined,
  };
  function write(targets:SourceRow[],value?:string){
    const next={...edits};
    for(const r of targets){
      const patch={...edits[r.line]};
      if(value===undefined || value===inputValue(field,original(r))) delete patch[field];
      else patch[field]=value;
      if(Object.keys(patch).length) next[r.line]=patch;
      else delete next[r.line];
    }
    change(next);
  }
  return <section className="value-editor" aria-label={customLabel(field)}>
    <div className="ins-tools"><h3>{customLabel(field)}</h3>
      <div className="ws-actions">
        {dirty && <button className="ws-link" disabled={busy} onClick={restore}><RotateCcw size={14}/> Restore column</button>}
        <button className="ws-secondary" disabled={busy} onClick={close}>Done</button>
      </div>
    </div>
    <p className="ws-help">{field==="reference"?"Enter a unique bank reference for each row. Choose the actual bank account under Destination account.":
      field==="amount"?"Use a positive number for money in and a minus sign for money out.":
      money?"Use a positive amount on only one side. Leave the other side blank or zero.":
      category?"Choose a suggestion or type a new category. New transactions make it available for future entries.":
      "Change individual rows or apply one value to the entire file."}</p>
    {category && <datalist id={listId}>{Array.from(names).map(name=><option key={name} value={name}/>)}</datalist>}
    {shared && rows.length>1 && <div className="ws-form edit-all">
      <label>One {title} for all rows<input {...attrs} value={bulk} onChange={e=>setBulk(e.target.value)}/></label>
      <button className="ws-secondary" disabled={busy||!bulk.trim()||(date&&(bulk<start||bulk>today))}
        onClick={()=>{write(rows,bulk);setBulk("");}}>Apply to all {rows.length} rows</button>
    </div>}
    {rows.slice(page*pageSize,(page+1)*pageSize).map(r=>{
      const value=edits[r.line]?.[field];
      const reference=edits[r.line]?.reference??r.cells[ref];
      return <div className="ws-form edit-one" key={r.line}>
        <div><b>Row {r.line}{reference && " · "+reference}</b>
          <small>File value · {original(r)||"Empty"}</small></div>
        <label>{labels[field]}<input {...attrs} aria-label={labels[field]+" for row "+r.line}
          inputMode={money?"decimal":undefined} value={value??inputValue(field,original(r))}
          onChange={e=>write([r],e.target.value)}/></label>
        <button className="ws-link" disabled={busy||value===undefined} aria-label={"Restore row "+r.line}
          onClick={()=>write([r])}>Reset</button>
      </div>;
    })}
    {rows.length>pageSize && <div className="ws-actions">
      <button className="ws-link" disabled={!page} onClick={()=>setPage(page-1)}>← Previous</button>
      <span>Page {page+1} of {Math.ceil(rows.length/pageSize)}</span>
      <button className="ws-link" disabled={(page+1)*pageSize>=rows.length} onClick={()=>setPage(page+1)}>Next →</button>
    </div>}
    <p className="ws-help">Choose Preview again below to check these values before posting.</p>
  </section>;
}
