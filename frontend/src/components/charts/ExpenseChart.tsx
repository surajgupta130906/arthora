import { useState } from "react";
import ReactECharts from "echarts-for-react";
import type { Dashboard } from "../../types/finance";
import { currency } from "../../lib/format";

const colors = ["#2dd4bf", "#818cf8", "#ffb454", "#f472b6", "#38bdf8", "#a3e635", "#fb7185", "#c084fc"];
const dayColors = ["#0d9488", "#6366f1", "#f59e0b", "#db2777", "#0284c7", "#65a30d", "#e74665", "#9333ea"];

export default function ExpenseChart({ categories, dark = true, onView }: {
  categories: Dashboard["expense_categories"]; dark?: boolean; onView: (category: string) => void;
}) {
  const [selected, setSelected] = useState("");
  const items = [...categories].sort((a, b) => Number(b.amount) - Number(a.amount));
  const total = items.reduce((sum, item) => sum + Number(item.amount), 0);
  const active = items.find(item => item.name === selected);
  const amount = active ? Number(active.amount) : total;
  const exact = amount.toLocaleString("en-IN", {style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2});
  const palette = dark ? colors : dayColors;
  const toggle = (name: string) => setSelected(current => current === name ? "" : name);
  const percent = (value: number) => (100 * value / total).toFixed(1) + "%";
  if (!total) return <p className="ws-help">Record expenses to see your spending breakdown.</p>;
  const option = {
    animation: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    animationDuration: 450,
    animationDurationUpdate: 220,
    tooltip: {
      trigger: "item", confine: true, renderMode: "richText",
      formatter: (p: { name: string; value: number }) =>
        p.name.slice(0, 26) + "\n" + currency(p.value) + "  ·  " + percent(p.value),
    },
    series: [{
      type: "pie", radius: ["61%", "83%"], selectedMode: "single", selectedOffset: 6,
      label: { show: false }, padAngle: 1.2,
      itemStyle: { borderRadius: 5, borderColor: dark ? "#141414" : "#ffffff", borderWidth: 2 },
      emphasis: { scaleSize: 6, itemStyle: { opacity: 1, shadowBlur: 12, shadowColor: "#0003" } },
      data: items.map((item, index) => ({
        name: item.name, value: Number(item.amount), selected: item.name === selected,
        itemStyle: { color: palette[index % palette.length], opacity: active && item !== active ? 0.32 : 1 },
      })),
    }],
  };
  return <div className="spending">
    <div className="donut-chart">
      <ReactECharts option={option} style={{ height: 230 }} onEvents={{ click: (p: {name: string}) => toggle(p.name) }}/>
      <div className="donut-center" aria-live="polite">
        <small>{active ? percent(amount) : "Total spent"}</small>
        <strong style={{fontSize: exact.length > 12 ? 12 : exact.length > 9 ? 14 : 17}}>{exact}</strong>
        {active && <small>{active.name}</small>}
      </div>
    </div>
    <div className="chart-legend">
      {items.map((item, index) => <button key={item.name} onClick={() => toggle(item.name)}
        aria-pressed={item === active} className="legend-item">
        <span className="legend-dot" style={{background: palette[index % palette.length]}}/>
        <span className="legend-name">{item.name}</span>
        <span>{percent(Number(item.amount))}</span>
        <strong>{currency(item.amount)}</strong>
      </button>)}
    </div>
    {active && <div className="spending-actions">
      <button className="ws-link" onClick={() => onView(active.name)}>View transactions →</button>
      <button className="ws-link" onClick={() => setSelected("")}>Show all expenses</button>
    </div>}
  </div>;
}
