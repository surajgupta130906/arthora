import { useState } from "react";
import ReactECharts from "echarts-for-react";

import type { Dashboard } from "../../types/finance";
import { currency } from "../../lib/format";

interface Props {
  categories: Dashboard["expense_categories"];
  dark?: boolean;
}

export default function ExpenseChart({
  categories,
  dark = true,
}: Props) {
  const [selected, setSelected] = useState("");

  const total = categories.reduce(
    (sum, item) => sum + Number(item.amount),
    0
  );

  const active = categories.find(
    (item) => item.name === selected
  );

  const amount = active ? Number(active.amount) : total;

  const option = {
    color: [
      "#80333E",
      "#64748b",
      "#b88954",
      "#477f82",
      "#8b719c",
      "#b16b65",
      "#4c6896",
    ],

    tooltip: {
      trigger: "item",
      formatter: "{b}: ₹{c} ({d}%)",
    },

    title: {
      text: currency(amount),
      subtext: active
        ? `${active.name} · ${
            total ? ((amount / total) * 100).toFixed(1) : 0
          }%`
        : "Total outflows",

      left: "center",
      top: "42%",

      textStyle: {
        color: dark ? "#f5f5f5" : "#0f172a",
        fontSize: 20,
      },

      subtextStyle: {
        color: "#a3a3a3",
      },
    },

    series: [
      {
        type: "pie",
        radius: ["58%", "80%"],
        selectedMode: "single",
        selectedOffset: 12,
        label: { show: false },

        itemStyle: {
          borderRadius: 5,
          borderColor: dark ? "#141414" : "#ffffff",
          borderWidth: 3,
        },

        emphasis: {
          scaleSize: 10,
          itemStyle: {
            shadowBlur: 18,
            shadowColor: "rgba(0,0,0,0.35)",
          },
        },

        data: categories.map((item) => ({
          name: item.name,
          value: Number(item.amount),
          selected: item.name === selected,
        })),
      },
    ],
  };

  return (
    <div>
      <ReactECharts
        option={option}
        style={{ height: 290 }}
        onEvents={{
          click: (event: { name: string }) =>
            setSelected((current) =>
              current === event.name ? "" : event.name
            ),
        }}
      />

      <div className="chart-legend">
        {categories.map((item, index) => (
          <button
            key={item.name}
            onClick={() =>
              setSelected((current) =>
                current === item.name ? "" : item.name
              )
            }
            className="legend-item"
          >
            <span
              className="legend-dot"
              style={{
                backgroundColor:
                  option.color[index % option.color.length],
              }}
            />
            <span>{item.name}</span>
            <strong>{currency(item.amount)}</strong>
          </button>
        ))}
      </div>
    </div>
  );
}