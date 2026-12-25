
import { useState } from "react";
import ReactECharts from "echarts-for-react";
import type { EChartsOption } from "echarts";

import type { Forecast } from "../../types/finance";
import { currency, compactMoney } from "../../lib/format";

interface Props {
  forecast: Forecast;
  baseline?: Forecast;
  dark?: boolean;
}

export default function CashFlowChart({
  forecast,
  baseline,
  dark = true,
}: Props) {
  const [today] = useState(() => new Date());

  const startDate = [
    today.getFullYear(),
    String(today.getMonth() + 1).padStart(2, "0"),
    String(today.getDate()).padStart(2, "0"),
  ].join("-");

  const dates = Array.from(
    new Set([
      startDate,
      ...forecast.timeline.map((event) => event.date),
      ...(baseline?.timeline.map(
        (event) => event.date
      ) ?? []),
    ])
  ).sort();

  function balances(
    data: Forecast
  ): [number, number][] {
    let balance = Number(data.opening_balance);
    let index = 0;

    return dates.map((date) => {
      while (
        index < data.timeline.length &&
        data.timeline[index].date <= date
      ) {
        balance = Number(
          data.timeline[index].projected_balance
        );

        index++;
      }

      return [
        new Date(`${date}T00:00:00`).getTime(),
        balance,
      ];
    });
  }

  const foreground = dark ? "#a3a3a3" : "#64748b";
  const border = dark ? "#292929" : "#e2e8f0";
  const accent = dark ? "#a94e5d" : "#2563eb";

  const option: EChartsOption = {
    animationDuration: 400,

    tooltip: {
      trigger: "axis",
      backgroundColor: dark ? "#1c1c1c" : "#ffffff",
      borderColor: border,
      textStyle: {
        color: dark ? "#f5f5f5" : "#0f172a",
      },
      valueFormatter: (value) =>
        currency(Number(value)),
    },

    legend: {
      show: Boolean(baseline),
      textStyle: {
        color: foreground,
      },
    },

    grid: {
      left: 15,
      right: 20,
      top: 45,
      bottom: 25,
      containLabel: true,
    },

    xAxis: {
      type: "time",

      axisLabel: {
        color: foreground,
        formatter: (value: number) =>
          new Date(value).toLocaleDateString(
            "en-IN",
            {
              day: "numeric",
              month: "short",
            }
          ),
      },

      axisLine: {
        lineStyle: {
          color: border,
        },
      },
    },

    yAxis: {
      type: "value",

      axisLabel: {
        color: foreground,
        formatter: (value: number) =>
          `${value < 0 ? "−" : ""}₹${compactMoney(
            Math.abs(value)
          )}`,
      },

      splitLine: {
        lineStyle: {
          color: border,
        },
      },
    },

    series: [
      {
        name: baseline
          ? "With payment delays"
          : "Expected cash balance",

        type: "line",
        step: "end",
        data: balances(forecast),
        symbolSize: 6,

        lineStyle: {
          width: 3,
          color: accent,
        },

        itemStyle: {
          color: accent,
        },

        areaStyle: {
          color: {
            type: "linear",
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              {
                offset: 0,
                color: dark
                  ? "rgba(128,51,62,0.35)"
                  : "rgba(37,99,235,0.20)",
              },
              {
                offset: 1,
                color: "rgba(128,51,62,0)",
              },
            ],
          },
        },

        markLine: {
          silent: true,
          symbol: "none",
          data: [{ yAxis: 0 }],

          lineStyle: {
            color: "#ef4444",
            type: "dashed",
          },

          label: {
            formatter: "₹0",
            color: foreground,
          },
        },
      },

      ...(baseline
        ? [
            {
              name: "Original plan",
              type: "line" as const,
              step: "end" as const,
              data: balances(baseline),
              symbol: "none",

              lineStyle: {
                color: "#64748b",
                type: "dashed" as const,
                width: 2,
              },
            },
          ]
        : []),
    ],
  };

  return (
    <ReactECharts
      option={option}
      notMerge
      style={{
        height: 320,
        width: "100%",
      }}
    />
  );
}
