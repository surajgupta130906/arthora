import type { Forecast, Money, PaymentImpact } from "../types/finance";

export type Timing = "scheduled" | "estimated" | "week" | "fortnight" | "severe";
export type BudgetDraft = { cost: string; due: string; months: number; reserve: string; timing: Timing };
export const timingLabels = {
  scheduled: "On schedule", estimated: "If customers pay late", week: "All +7 days",
  fortnight: "All +15 days", severe: "All +90 days",
};
const shifts = { scheduled: 0, estimated: 0, week: 7, fortnight: 15, severe: 90 };
const scale = 10000;
const units = (amount: Money) => Math.round(Number(amount) * scale);
const rupees = (amount: number) => amount / scale;
const iso = (d: Date) => d.toISOString().slice(0, 10);
const day = (s: string) => new Date(s + "T00:00:00Z");
const valid = (s: string) => /^\d{4}-\d\d-\d\d$/.test(s) && Number.isFinite(day(s).getTime()) && iso(day(s)) === s;

function shift(date: string, days: number) {
  const d = day(date);
  d.setUTCDate(d.getUTCDate() + days);
  return d.getUTCFullYear() > 9999 ? "9999-12-31" : iso(d);
}

// Keep the original day of month, even after February or a 30-day month.
function month(date: string, offset: number) {
  const d = day(date);
  const anchor = d.getUTCDate();
  d.setUTCMonth(d.getUTCMonth() + offset + 1, 0);
  d.setUTCDate(Math.min(anchor, d.getUTCDate()));
  return iso(d);
}

export function optionsFor(forecast: Forecast, impacts?: Record<number, PaymentImpact>) {
  const pending = forecast.timeline.filter(e => e.type === "inflow");
  const scored = pending.filter(e => impacts?.[e.event_id]?.scheduled === e.date).length;
  const choices: Timing[] = ["scheduled"];
  if (scored) choices.push("estimated");
  if (pending.length) choices.push("week", "fortnight", "severe");
  return { choices, scored, count: pending.length,
    initial: scored ? "estimated" as const : pending.length ? "fortnight" as const : "scheduled" as const };
}

type Point = { date: string; scheduled: number; delayed: number; planned: number; bills: string[]; count: number; instalment: boolean };
function summary(points: Point[], key: "scheduled" | "delayed" | "planned") {
  let low = points[0], first: Point | undefined, recovery: Point | undefined;
  for (const point of points) {
    if (point[key] < low[key]) low = point;
    if (point[key] < 0) first ??= point;
    else if (first) recovery ??= point;
  }
  return { low: low[key], lowDate: low.date, gap: Math.max(0, -low[key]), first, recovery };
}

// Compare daily closing balances. As in the forecast, all receipts precede
// bills on a given day. Only the timing of inflows changes in a stress test.
export function projectBudget(forecast: Forecast, impacts: Record<number, PaymentImpact> | undefined,
  draft: BudgetDraft, replaceBill?: number) {
  const { timing, cost, due, months, reserve } = draft;
  const today = forecast.as_of ?? "";
  const amount = units(cost), floor = units(reserve);
  if (!today || !valid(due) || !Number.isInteger(months) || months < 1 || months > 12 ||
      ![cost, reserve].every(v => v === "" || /^(?:\d+(?:\.\d{1,2}0{0,2})?|\.\d{1,2})$/.test(v)) ||
      !valid(month(due, months - 1))) return;
  const shifted: { id:number; name:string; amount:number; start:string; arrival:string }[] = [];
  const moves = new Map<string, { scheduled: number; delayed: number; count: number; bills: string[] }>();
  function at(date: string) {
    const key = date < today ? today : date;
    if (!moves.has(key)) moves.set(key, { scheduled: 0, delayed: 0, count: 0, bills: [] });
    return moves.get(key)!;
  }
  at(today);
  let magnitude = Math.abs(units(forecast.opening_balance)) + amount * months + floor;
  for (const e of forecast.timeline) {
    if (e.type === "outflow" && replaceBill != null && e.event_id === -replaceBill) continue;
    const value = units(e.amount);
    magnitude += value;
    if (e.type === "outflow") {
      at(e.date).scheduled -= value;
      at(e.date).delayed -= value;
      at(e.date).bills.push(e.name);
    } else {
      const impact = impacts?.[e.event_id];
      const date = timing === "estimated" && impact?.scheduled === e.date
        ? impact.arrival : shift(e.date, shifts[timing]);
      if (date > e.date) shifted.push({id:e.event_id, name:e.name, amount:rupees(value), start:e.date, arrival:date});
      at(e.date).scheduled += value;
      at(date).delayed += value;
    }
  }
  if (!Number.isSafeInteger(magnitude)) return;
  for (let i = 0; i < months; i++) at(month(due, i)).count++;
  let scheduled = units(forecast.opening_balance), delayed = scheduled, count = 0;
  let limit = Infinity, onTime = Infinity, limitingDate = "";
  const points: Point[] = [];
  for (const date of [...moves.keys()].sort()) {
    const move = moves.get(date)!;
    scheduled += move.scheduled;
    delayed += move.delayed;
    count += move.count;
    // Each subsequent balance must cover every draft instalment paid so far.
    if (count) {
      const capacity = (delayed - floor) / count;
      if (capacity < limit) { limit = capacity; limitingDate = date; }
      onTime = Math.min(onTime, (scheduled - floor) / count);
    }
    points.push({ date, scheduled: rupees(scheduled), delayed: rupees(delayed),
      planned: rupees(delayed - amount * count), count, bills: move.bills, instalment: amount > 0 && move.count > 0 });
  }
  const cap = (value: number) => Math.max(0, Math.floor(value / (scale / 100)) / 100);
  const firstBreach = points.find(p => p.count && units(p.planned) < floor);
  const earlier = points.find(p => !p.count && units(p.delayed) < floor);
  let later: string | undefined;
  if (firstBreach && amount > 0) {
    // A conservative alternative for a series reserves all instalments
    // from the start, even though some may be paid later.
    for (const p of points.slice().reverse()) {
      if (p.date <= due || units(p.delayed) - amount * months < floor) break;
      if (valid(month(p.date, months - 1))) later = p.date;
    }
  }
  return { points, shifted, scheduled: summary(points, "scheduled"), delayed: summary(points, "delayed"),
    planned: summary(points, "planned"), firstBreach, earlier, later, limitingDate,
    limit: cap(limit), onTime: cap(onTime), amount: rupees(amount), reserve: rupees(floor) };
}

export type Projection = NonNullable<ReturnType<typeof projectBudget>>;
