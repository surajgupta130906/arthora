import ReactECharts from "echarts-for-react";
import type { EChartsOption } from "echarts";
import type { Intelligence } from "../../types/finance";
import { compactMoney, currency, formatDate } from "../../lib/format";

export default function RiskChart({ timeline, days, dark }: {
  timeline: Intelligence["liquidity"]["timeline"]; days: number; dark: boolean;
}) {
  const points = timeline.slice(0, days + 1);
  const muted = dark ? "#c1c1cb" : "#475569";
  const plan = dark ? "#c5a4ff" : "#7c3aed";
  const typical = dark ? "#40d9c1" : "#087f72";
  const option: EChartsOption = {
    animation: false,
    grid: { left: 2, right: 18, top: 18, bottom: 10, containLabel: true },
    tooltip: {
      trigger: "axis", confine: true, renderMode: "richText",
      backgroundColor: dark ? "#10192c" : "#fff", textStyle: { color: muted, fontSize: 12 },
      formatter(params) {
        const row = points[(Array.isArray(params) ? params[0] : params).dataIndex];
        return [formatDate(row.date), "Scheduled   " + currency(row.scheduled),
          "Typical   " + currency(row.p50), "Lower 10%   " + currency(row.p10),
          "Upper 10%   " + currency(row.p90)].join("\n");
      },
    },
    xAxis: { type: "category", data: points.map(p => p.date), boundaryGap: false,
      axisLabel: { color: muted, hideOverlap: true, formatter: (v: string) => formatDate(v).slice(0, 6) },
      axisLine: { onZero: false } },
    yAxis: { type: "value", splitNumber: 4, splitLine: { lineStyle: { color: dark ? "#2c3e58" : "#dce4ee" } },
      axisLabel: { color: muted, formatter: (v: number) => (v < 0 ? "−" : "") + "₹" + compactMoney(Math.abs(v)) } },
    series: [
      { type: "line", stack: "range", stackStrategy: "all", symbol: "none", step: "end",
        lineStyle: { opacity: 0 }, data: points.map(p => p.p10) },
      { type: "line", stack: "range", stackStrategy: "all", symbol: "none", step: "end",
        lineStyle: { opacity: 0 }, areaStyle: { color: typical, opacity: .18 }, data: points.map(p => p.p90 - p.p10) },
      { type: "line", symbol: "none", step: "end", data: points.map(p => p.p50),
        lineStyle: { width: 3, color: typical },
        markLine: { silent: true, symbol: "none", label: { show: false },
          lineStyle: { color: "#ce973f", type: "dashed" }, data: [{ yAxis: 0 }] } },
      { type: "line", symbol: "none", step: "end", data: points.map(p => p.scheduled),
        lineStyle: { width: 2, type: "dashed", color: plan } },
    ],
  };
  return <div className="risk-plot">
    <div className="risk-key"><span style={{color:plan}}>┄ Scheduled</span>
      <span style={{color:typical}}>━ Typical</span><span>Shaded area · middle 80%</span></div>
    <ReactECharts option={option} notMerge style={{height: 230}}/>
  </div>;
}
