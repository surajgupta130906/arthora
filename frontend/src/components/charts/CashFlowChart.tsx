import { PillGroup } from "../MotionControls";
import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import ReactECharts from "echarts-for-react";
import type { EChartsOption } from "echarts";
import type { Forecast } from "../../types/finance";
import { currency, compactMoney, formatDate } from "../../lib/format";
import { forecastWindow, horizonSummary } from "../../lib/forecastWindow";

export default function CashFlowChart({ forecast, baseline, dark = true }: {
  forecast: Forecast; baseline?: Forecast; dark?: boolean;
}) {
  const [days, setDays] = useState(0);
  const [picked, setPicked] = useState("");
  const [today] = useState(() => new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Kolkata" }));
  const { dates, values, original } = forecastWindow(forecast.as_of ?? today, days, forecast, baseline);
  const totals = horizonSummary(forecast, dates[dates.length-1]);
  const index = dates.includes(picked) ? dates.indexOf(picked) : dates.length - 1;
  const events = forecast.timeline.filter(e => e.date === dates[index]);
  const timestamps = dates.map(date => new Date(date + "T00:00:00").getTime());
  const foreground = dark ? "#b4b5bf" : "#526078";
  const border = dark ? "#2c3e58" : "#dce4ee";
  const accent = dark ? "#40d9c1" : "#2563eb";
  const comparison = dark ? "#c4a0ff" : "#8b45da";
  const options: EChartsOption = {
    animation: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    animationDuration: 400,
    tooltip: {
      trigger: "axis", confine: true, renderMode: "richText",
      backgroundColor: dark ? "#10192c" : "#fff", borderColor: border,
      textStyle: { color: dark ? "#f5f5f5" : "#0f172a", fontSize: 12 },
      axisPointer: { snap: true, lineStyle: { color: foreground, type: "dashed" } },
      formatter: params => {
        const points = Array.isArray(params) ? params : [params];
        if (!points.length) return "";
        const i = points[0].dataIndex;
        return [formatDate(dates[i]), ...points.map(p =>
          p.seriesName + "   " + currency((p.value as number[])[1]))].join("\n");
      },
    },
    legend: { show: Boolean(baseline), top: 0, textStyle: { color: foreground, fontSize: 11 } },
    grid: { left: 6, right: 18, top: baseline ? 48 : 20, bottom: 15, containLabel: true },
    xAxis: {
      type: "time", min: timestamps[0], max: timestamps.at(-1), splitNumber: 5,
      axisLabel: { hideOverlap: true, color: foreground, fontSize: 11,
        formatter: (v: number) => new Date(v).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) },
      axisLine: { onZero: false, lineStyle: { color: border } },
    },
    yAxis: {
      type: "value", splitNumber: 4,
      axisLabel: { color: foreground, fontSize: 11, formatter: (v: number) =>
        (v < 0 ? "−" : "") + "₹" + compactMoney(Math.abs(v)) },
      splitLine: { lineStyle: { color: border, type: "dashed" } },
    },
    series: [{
      name: baseline ? "With delays" : "Cash balance", type: "line", step: "end",
      data: values.map((v, i) => [timestamps[i], v]), symbol: "circle",
      symbolSize: (_, p) => p.dataIndex === index ? 11 : dates.length > 50 ? 3 : 7,
      lineStyle: { width: 3, color: accent }, itemStyle: { color: accent },
      areaStyle: { color: {
        type: "linear", x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [{ offset: 0, color: accent + "65" }, { offset: 1, color: accent + "04" }],
      } },
      markLine: { silent: true, symbol: "none", data: [{ yAxis: 0 }],
        lineStyle: { color: "#ce973f", type: "dashed" }, label: { show: false } },
    }, ...(original ? [{
      name: "Original plan", type: "line" as const, step: "end" as const, symbol: "none",
      data: original.map((v, i) => [timestamps[i], v]),
      lineStyle: { color: comparison, type: "dashed" as const, width: 2 }, itemStyle: { color: comparison },
    }] : [])],
  };
  return <div className="projection">
    <PillGroup className="chart-ranges" label="Chart time range">
      {[7, 30, 60, 0].map(range => <button key={range} aria-pressed={days === range}
        onClick={() => { setDays(range); setPicked(""); }}>{range ? range + "D" : "All"}</button>)}
    </PillGroup>
    <div className="op-range" aria-live="polite">
      <span>{baseline ? "With delays" : "Cash flow"} through<strong>{formatDate(dates[dates.length-1])}</strong></span>
      <span>Expected in<strong>{currency(totals.received)}</strong></span>
      <span>Due out<strong>{currency(totals.spent)}</strong></span>
      <span>Closing cash<strong>{currency(totals.closing)}</strong></span>
      <span>Peak shortage<strong className={totals.gap ? "negative" : ""}>{currency(totals.gap)}</strong></span>
    </div>
    {dates.length === 1 ? <p className="ws-help">No future dates scheduled. Add a receipt or bill to see the trend.</p> :
      <ReactECharts option={options} notMerge style={{height: baseline ? 280 : 230}} onEvents={{
        click: (p: { dataIndex: number }) => { if (dates[p.dataIndex]) setPicked(dates[p.dataIndex]); },
      }}/>}
    <div className="chart-inspector">
      <button aria-label="Previous chart date" disabled={!index} onClick={() => setPicked(dates[index-1])}><ChevronLeft size={18}/></button>
      <div aria-live="polite">
        <small>{formatDate(dates[index])} · Closing cash</small>
        <strong className={values[index] < 0 ? "negative" : ""}>{currency(values[index])}</strong>
        {original && <small>Original plan {currency(original[index])}</small>}
        {events.map(e => <small key={e.event_id}>{e.name} · {e.type === "inflow" ? "+" : "−"}{currency(e.amount)}</small>)}
      </div>
      <button aria-label="Next chart date" disabled={index === dates.length - 1} onClick={() => setPicked(dates[index+1])}><ChevronRight size={18}/></button>
    </div>
  </div>;
}
