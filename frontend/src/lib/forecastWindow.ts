import type { Forecast } from "../types/finance";

export function forecastWindow(start: string, days: number, forecast: Forecast, baseline?: Forecast) {
  const end = days ? new Date(Date.parse(start) + days * 86400000).toISOString().slice(0, 10) : "";
  const dates = [...new Set([start, ...forecast.timeline.map(e => e.date),
    ...(baseline?.timeline.map(e => e.date) ?? []), ...(end ? [end] : [])])]
    .filter(date => date >= start && (!end || date <= end)).sort();
  function balances(plan: Forecast) {
    let index = 0;
    let current = Number(plan.opening_balance);
    return dates.map(date => {
      while (index < plan.timeline.length && plan.timeline[index].date <= date) {
        current = Number(plan.timeline[index++].projected_balance);
      }
      return current;
    });
  }
  return { dates, values: balances(forecast), original: baseline && balances(baseline) };
}
