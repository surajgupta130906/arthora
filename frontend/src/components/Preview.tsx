import { PillGroup } from "./MotionControls";
import { useState } from "react";
import { CircleCheck, Clock3, TriangleAlert } from "lucide-react";

// Fictional example in thousands of rupees, including a one-lakh invoice.
export default function Preview() {
  const [late, setLate] = useState(false);
  const days = [0,3,5,8,12,15,18,20];
  const values = [70,20,120,40,120,90,150,150].map((cash, i) =>
    late && days[i] >= 5 && days[i] < 20 ? cash - 100 : cash);
  const x = (day: number) => 51 + day * 18;
  const y = (cash: number) => 144 - cash * .8;
  const line = values.map((v,i) => i ? "H"+x(days[i])+" V"+y(v) : "M51 "+y(v)).join(" ");
  return <section className="sample" aria-label="Example forecast">
    <div className="sample-head"><div><span>Example forecast</span><h2>₹1,00,000 invoice</h2></div>
      <PillGroup className="ins-options" label="Example invoice timing">
        <button aria-pressed={!late} onClick={() => setLate(false)}>On time</button>
        <button aria-pressed={late} onClick={() => setLate(true)}>15 days late</button>
      </PillGroup>
    </div>
    <svg viewBox="-6 0 448 236" role="img" aria-label={late ? "Cash falls ₹60,000 below zero on payday" : "Cash stays positive through payday"}>
      <defs><linearGradient id="sample-fill" x1="0" y1="0" x2="0" y2="1">
        <stop stopColor="currentColor" stopOpacity=".3"/><stop offset="1" stopColor="currentColor" stopOpacity=".015"/>
      </linearGradient></defs>
      {[150,75,0,-75].map(v => <g key={v}>
        <path d={"M51 "+y(v)+"H411"} stroke={v ? "var(--border)" : "var(--muted)"} strokeDasharray={v ? "3 4" : ""}/>
        <text x="41" y={y(v)+4} textAnchor="end">{v === 0 ? "₹0" : v < 0 ? "−₹75k" : v === 150 ? "₹1.5L" : "₹75k"}</text>
      </g>)}
      <path d={line+" V208 H51Z"} fill="url(#sample-fill)"/>
      <path d={line} stroke="currentColor" strokeWidth="3" strokeLinejoin="round" fill="none"/>
      {values.map((v,i) => <circle key={i} cx={x(days[i])} cy={y(v)} r={i === 3 ? 6 : 3}
        fill={v < 0 ? "var(--gold)" : "currentColor"} stroke="var(--surface)" strokeWidth="1.5"/>)}
      {[0,5,10,15,20].map(d => <text key={d} x={x(d)} y="226" textAnchor="middle">{d ? "Day "+d : "Today"}</text>)}
    </svg>
    <div className={'sample-status' + (late ? ' caution' : '')} aria-live="polite">
      {late ? <TriangleAlert size={21}/> : <CircleCheck size={21}/>}
      <div><strong>{late ? "₹60,000 short on payday" : "Staff wages covered"}</strong>
        <small>{late ? "Collect ₹60,000 by day 8 to cover wages." : "₹40,000 left after paying wages on day 8."}</small></div>
    </div>
    <small className="sample-tip"><Clock3 size={14}/> Switch the payment date to see the impact.</small>
  </section>;
}
