import type { useBudgetInputs } from "../lib/useBudgetInputs";
import { useState } from "react";
import ReactECharts from "echarts-for-react";
import type { EChartsOption } from "echarts";
import { ArrowRight, CalendarClock, ChevronRight, CircleCheck, Clock3, Landmark, Wallet, Waves } from "lucide-react";
import type { Forecast, Intelligence, PaymentImpact } from "../types/finance";
import { optionsFor, projectBudget, timingLabels, type BudgetDraft, type Projection, type Timing } from "../lib/delayBudget";
import { compactMoney, currency, formatDate } from "../lib/format";
import { useReport } from "../lib/useReport";
import type { Receipt, Risk } from "./Insights";
import "./DelayPlanner.css";

type Scores = Pick<Intelligence, "payments" | "impacts">;
type Schedule = { forecast: Forecast; impacts?: Record<number, PaymentImpact> };
const shortDate = (date: string) => new Date(date + "T00:00:00").toLocaleDateString("en-IN", {day:"numeric",month:"short"});
const cash = (n: number) => n % 1 ? currency(n) : "₹" + n.toLocaleString("en-IN");

function TimingSelect({ forecast, impacts, timing, change }: Schedule & {timing: Timing; change: (t: Timing) => void}) {
  const { choices } = optionsFor(forecast, impacts);
  return <select aria-label="Payment scenario" value={timing} onChange={e => change(e.target.value as Timing)}>
    {choices.map(k => <option key={k} value={k}>{timingLabels[k]}</option>)}
  </select>;
}

function assumption({forecast, impacts}: Schedule, timing: Timing) {
  const { scored, count } = optionsFor(forecast, impacts);
  if (!count) return "No pending receipts. Only current cash and planned bills are included.";
  if (timing === "scheduled") return "All receipts arrive as scheduled.";
  if (timing === "estimated") return scored + (scored === 1 ? " invoice moves to its" : " invoices move to their") +
    " estimated late " + (scored === 1 ? "date. " : "dates. ") + (count - scored ? (count - scored) + " unscored stay on schedule." : "This tests delays together.");
  return "Every receipt moves " + timingLabels[timing].slice(5) + " past schedule. This is a stress test.";
}

function Timeline({ result, timing }: { result: Projection; timing: Timing }) {
  const { points, amount, reserve } = result;
  const lines: ["scheduled" | "delayed" | "planned", string, string][] = [];
  if (timing !== "scheduled") lines.push(["scheduled", "On schedule", "#acbfff"]);
  lines.push(["delayed", timing === "scheduled" ? "On schedule" : "With delays", "#52e5ce"]);
  if (amount) lines.push(["planned", "With budget", "#ffcb78"]);
  const option: EChartsOption = {
    animation: false,
    grid: {left: 4, right: 25, top: 15, bottom: 3, containLabel: true},
    tooltip: { trigger: "axis", confine: true, renderMode: "richText", backgroundColor:"#0b1931",
      borderColor:"#465574", textStyle:{ color:"#f1f6ff", fontSize:12 },
      formatter(params) {
        const p = points[(Array.isArray(params) ? params[0] : params).dataIndex];
        return [formatDate(p.date), ...lines.map(([k, label]) => label + "   " + currency(p[k]))].join("\n");
      } },
    xAxis: { type:"category", data:points.map(p => p.date), boundaryGap:false,
      axisLine:{onZero:false, lineStyle:{color:"#435879"}}, axisTick:{show:false},
      axisLabel:{color:"#bfd1eb", hideOverlap:true, formatter:shortDate} },
    yAxis: {type:"value", splitNumber:3, splitLine:{lineStyle:{color:"#ffffff18"}},
      axisLabel:{color:"#bfd1eb", formatter:(v: number) => (v < 0 ? "−" : "") + "₹" + compactMoney(Math.abs(v))} },
    series: lines.map(([key,,color], i) => ({
      type:"line", step:"end", showSymbol:points.length < 12, symbol:"circle", symbolSize:5,
      itemStyle:{color}, lineStyle:{color, width:key === "scheduled" ? 2 : 3, type:key === "scheduled" ? "dashed":"solid"},
      data:points.map(p => p[key]),
      ...(i === lines.length-1 ? {areaStyle:{color, opacity:.09}, markLine: {
        symbol:"none", silent:true, label:{show:false}, lineStyle:{color:"#ffc27c",type:"dotted"},
        data:[{yAxis:reserve}] }} : {}),
    })),
  };
  return <>
    <ReactECharts option={option} notMerge style={{height:174}}/>
    <div className="dp-legend">{lines.map(([key,label,color]) => <span key={key} style={{color}}>{label}</span>)}
      <span>Closing cash · event dates</span></div>
  </>;
}

function Focus({ result, timing, children }: { result: Projection; timing: Timing; children: React.ReactNode }) {
  const { first, recovery, gap, low, lowDate } = result.planned;
  const more = recovery && result.points.find(p => p.date > recovery.date && p.planned < 0);
  return <section className="dp-focus">
    <div className="dp-head"><span><Waves size={18}/> Cash outlook</span>{children}</div>
    <div aria-live="polite">
      <h2>{first ? <>Short by {cash(-first.planned)} on {formatDate(first.date)}</> : "All planned bills are covered"}</h2>
      <p>{first ? <>{first.date !== lowDate && <>Peak gap {cash(gap)} on {formatDate(lowDate)} · </>}{recovery ? "Cash recovers on " + formatDate(recovery.date) : "No recovery in this schedule"}{more && " · Short again " + shortDate(more.date)}</>
        : <>Lowest closing balance {cash(low)} on {formatDate(lowDate)}</>}</p>
    </div>
    <Timeline result={result} timing={timing}/>
  </section>;
}

function Exposure({pending, risk, inspect}: {pending:Receipt[]; risk?:Scores; inspect:(id:number)=>void}) {
  const [expanded, expand] = useState(false);
  const scores = new Map(risk?.payments.map(p => [p.payment_id,p]));
  const rows = pending.map(p => ({p, score:scores.get(p.id), impact:risk?.impacts?.[p.id]}))
    .sort((a,b) => Number(b.p.days_until_due < 0) - Number(a.p.days_until_due < 0) ||
      (b.score?.late_probability ?? -1) - (a.score?.late_probability ?? -1) ||
      (b.impact?.extra_gap ?? 0) - (a.impact?.extra_gap ?? 0));
  if (!rows.length) return null;
  return <section className="panel dp-exposure">
    <div className="ins-tools"><h2>Who might pay late?</h2><span className="ws-help">{rows.length} open · Overdue first, then highest risk</span></div>
    <p className="ws-help">{risk ? "Select an invoice to see which bills it affects and how much to collect early. Each row tests one delay." : "Select an invoice to check its dates. Customer predictions need more payment history."}</p>
    <div className="dp-grid dp-labels"><span>Customer</span><span>Late risk</span><span>Delay if late</span><span>Due → If late</span><span>Extra cash gap</span></div>
    {rows.slice(0, expanded ? rows.length : 4).map(({p,score,impact}) => {
      const pct = score ? (100 * score.late_probability).toFixed(1) + "%" : "";
      return <button className="dp-grid" key={p.id} onClick={() => inspect(p.id)}>
        <span className="dp-identity"><i>{p.name.slice(0,1).toUpperCase()}</i><span><b>{p.name}</b><small>{cash(Number(p.outstanding))} · #{p.id}</small></span></span>
        <span className="dp-rate">{p.days_until_due < 0 ? "Overdue" : score ? pct : "Unscored"}
          {score && <i><span style={{width:pct}}/></i>}</span>
        <span>{p.days_until_due < 0 ? -p.days_until_due + "d overdue" : score ? score.estimated_days_if_late.toFixed(1) + " days" : "Unknown"}</span>
        <span>{shortDate(p.due)} → {impact ? shortDate(impact.arrival) : "Check dates"}</span>
        <span className={impact?.extra_gap ? "dp-caution" : ""}>{impact ? cash(Number(impact.extra_gap)) : "—"}<small> extra gap</small></span>
        <ChevronRight size={16}/>
      </button>;
    })}
    {rows.length > 4 && <button className="ws-link" onClick={() => expand(!expanded)}>{expanded ? "Show fewer" : "See all " + rows.length + " invoices"}</button>}
  </section>;
}

type Props = Schedule & { inputs:ReturnType<typeof useBudgetInputs>; pending: Receipt[]; risk?: Scores; planner: boolean; inspect: (id:number)=>void;
  plan:()=>void; create?:(draft:BudgetDraft)=>void; detail:()=>void; detailLabel:string };

export default function DelayPlanner(props: Props) {
  const { forecast, planner, risk, pending, inspect, impacts, create } = props;
  const { choice, choose, cost, setCost, reserve, setReserve, date, setDate, months, setMonths } = props.inputs;
  const today = forecast.as_of ?? "";
  const { choices, initial } = optionsFor(forecast, impacts);
  const timing = choice && choices.includes(choice) ? choice : initial;
  const draft = {timing, cost:planner ? cost : "", reserve:planner ? reserve : "", due:planner ? date || today : today, months:planner ? months : 1};
  const result = projectBudget(forecast, impacts, draft);
  const picker = <TimingSelect {...props} timing={timing} change={choose}/>;
  const first = result?.delayed.first;
  const missing = first && result?.shifted.filter(m => m.start <= first.date && first.date < m.arrival)
    .sort((a,b) => b.amount-a.amount)[0];
  return <div className="ins-stack dp">
    {planner && <section className="panel dp-fields">
      <div className="ins-tools"><h2>Can I afford a new expense?</h2><span className="ws-help">Preview only · Nothing saved</span></div>
      <div className="ws-form">
        <label>Payment scenario{picker}</label>
        <label>Amount per bill (₹)<input type="number" min="0.01" step="0.01" placeholder="e.g. 25000" value={cost} onChange={e => setCost(e.target.value)}/></label>
        <label>First due date<input type="date" min={today} value={date || today} onChange={e=>setDate(e.target.value)}/></label>
        <label>Frequency<select value={months} onChange={e=>setMonths(Number(e.target.value))}>
          <option value={1}>One time</option>{Array.from({length:11},(_,i)=><option key={i} value={i+2}>Monthly × {i+2}</option>)}</select></label>
        <label>Cash to keep aside (₹)<input type="number" min="0" step="0.01" placeholder="0" value={reserve} onChange={e=>setReserve(e.target.value)}/></label>
      </div>
    </section>}
    {!result || draft.due < today ? <p role="status">Check the amount, reserve and dates. Use today or a later date and up to two decimal places.</p> :
      <div className={"dp-split" + (planner ? " dp-planning" : "")}>
        <Focus result={result} timing={timing}>{planner ? <span>{timingLabels[timing]}</span> : picker}</Focus>
        <section className="panel dp-next">
          {planner ? <>
            <BudgetVerdict result={result} months={months} setCost={setCost} setDate={setDate}/>
            {create ? <button disabled={!result.amount} className="ws-primary" onClick={() => create(draft)}>Continue to budget form <ArrowRight size={16}/></button>
              : <p className="ws-help">Read-only workspace. Try different amounts and dates here.</p>}
          </> : <>
            <span className="dp-kicker"><Wallet size={17}/> Before you spend</span>
            <strong>{cash(result.limit)}</strong>
            <p>{result.limit ? "Available for a new expense today after covering all listed bills in this scenario." : "No room for new spending today under this scenario."}</p>
            {timing !== "scheduled" && <div className="dp-compare">On schedule <b>{cash(result.onTime)}</b></div>}
            <button className="ws-primary" onClick={props.plan}>Plan a budget <ArrowRight size={16}/></button>
            <div className="dp-tip">
              <b><CalendarClock size={16}/> {first ? "First shortfall" : "Next step"}</b>
              <p>{first ? (first.bills.length ? first.bills.join(", ") + " · " : "") + "Arrange " + cash(-first.delayed) + " by " + formatDate(first.date) + "."
                : "Compare a longer delay before committing to new spending."}</p>
              {missing && <button className="ws-link dp-missing" onClick={() => inspect(missing.id)}>
                {missing.name} · {cash(missing.amount)} moves to {shortDate(missing.arrival)} →</button>}
              <button className="ws-link" onClick={props.detail}>{props.detailLabel} →</button>
            </div>
          </>}
        </section>
      </div>}
    <p className="ws-help dp-note">{assumption(props,timing)} Receipts count before bills on the same day. {planner && "The reserve applies from the first due date. Only recorded commitments are included."}</p>
    {result?.planned.first && <details className="dp-gaps"><summary>See shortfall dates and affected payments</summary>
      {result.points.filter((p,i,points)=>p.planned < 0 || (i > 0 && points[i-1].planned < 0)).map(point =>
        <div className="ins-row" key={point.date}>
          <span>{formatDate(point.date)} · {point.bills.concat(point.instalment ? ["New expense"] : []).join(", ") || "Closing balance"}</span>
          <strong>{point.planned < 0 ? cash(-point.planned) + " short" : "Recovered to " + cash(point.planned)}</strong>
        </div>)}
    </details>}
    {!planner && <Exposure pending={pending} risk={risk} inspect={inspect}/>}
  </div>;
}

function BudgetVerdict({ result:r, months, setCost, setDate }: {
  result: Projection; months:number; setCost:(v:string)=>void; setDate:(v:string)=>void;
}) {
  const {limit, firstBreach, earlier, amount, reserve, later} = r;
  const wording = months > 1 ? " per month" : "";
  return <div className="dp-verdict" aria-live="polite">
    <span className="dp-kicker"><Landmark size={16}/> Budget limit{wording}</span>
    <strong>{cash(limit)}</strong>
    <p>The tightest date for this budget is {formatDate(r.limitingDate)}.</p>
    <div className="dp-compare">On schedule <b>{cash(r.onTime)}{wording}</b></div>
    {earlier && <p className="dp-caution">An earlier {earlier.delayed < 0 ? "shortage" : "reserve gap"} on {formatDate(earlier.date)} still needs attention.</p>}
    {firstBreach ? <>
      <b className="dp-caution"><Clock3 size={16}/> {amount > 0 ? "Revise this budget" : "No room for new spending"}</b>
      <p>By {formatDate(firstBreach.date)}, you need {cash(Number((reserve - firstBreach.planned).toFixed(4)))} more to {reserve ? "keep your reserve" : "cover payments"}.</p>
      {r.delayed.gap > 0 && <p>Without this expense, the peak gap is {cash(r.delayed.gap)}.</p>}
      {limit > 0 && <button type="button" className="ws-link" onClick={() => setCost(String(limit))}>Reduce to {cash(limit)}{wording} →</button>}
      {later && <button type="button" className="ws-link" onClick={() => setDate(later)}>{months > 1 ? "Start on " : "Move to "}{formatDate(later)} →</button>}
    </> : amount > 0 ? <>
      <b className="positive"><CircleCheck size={16}/> Fits from the due date</b>
      <p>{cash(Number((amount*months).toFixed(2)))} total. All listed bills and the cash reserve stay covered from that date.</p>
    </> : <p>Enter an amount to test it against every later bill.</p>}
  </div>;
}

export function BillCheck({token,orgId,revision,replaceBill,draft,change}:{
  token:string; orgId:number; revision:number; replaceBill?:number;
  draft:Omit<BudgetDraft,"timing"> & { timing?: Timing }; change:(update:Partial<BudgetDraft>)=>void;
}) {
  const path = "/workspaces/" + orgId;
  const schedule = useReport<Forecast>(token,path+"/forecast",revision,1);
  const risk = useReport<Risk>(token,path+"/risk-intelligence",revision,1);
  if (!schedule || !risk) return <p className="ws-help" role="status">Checking cash if customers pay late…</p>;
  const forecast = schedule.data;
  if (!forecast) return <p className="ws-help" role="alert">Budget preview unavailable. Check the cash forecast before saving.</p>;
  const impacts = risk.data?.status === "estimated" ? risk.data.impacts : undefined;
  const {choices,initial} = optionsFor(forecast, impacts);
  const timing = draft.timing && choices.includes(draft.timing) ? draft.timing : initial;
  const result = projectBudget(forecast, impacts, {...draft,timing}, replaceBill);
  return <section className="dp dp-inline">
    <div>
      <h3>Will this fit if payments slip?</h3>
      {draft.timing && draft.timing !== timing && <p className="dp-caution">The selected scenario is unavailable. Review the replacement below.</p>}
      <TimingSelect forecast={forecast} impacts={impacts} timing={timing} change={value=>change({timing:value})}/>
      <label>Cash to keep aside (₹)<input type="number" min="0" step="0.01" value={draft.reserve} placeholder="0" onChange={e=>change({reserve:e.target.value})}/></label>
      <p className="ws-help">{assumption({forecast,impacts},timing)} {risk.error && "Prediction unavailable. "}Preview only. Receipt dates and cash reserves are not saved.</p>
    </div>
    {result ? <BudgetVerdict result={result} months={draft.months} setCost={cost=>change({cost})} setDate={due=>change({due})}/>
      : <p role="status">Check the amount, reserve, dates and number of bills to see the preview.</p>}
  </section>;
}
