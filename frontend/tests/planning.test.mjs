import test from "node:test";
import assert from "node:assert/strict";
import { budgetCsv, budgetLabel } from "../src/lib/budgetReport.ts";

test("spending alerts distinguish missing budgets, overspending and exact amounts", () => {
  assert.equal(budgetLabel({budget:0, spent:"15", variance:-15}), "Unbudgeted");
  assert.equal(budgetLabel({budget:"5", spent:"15", variance:"-10"}), "Over budget");
  assert.equal(budgetLabel({budget:5, spent:5, variance:0}), "On budget");
  assert.equal(budgetLabel({budget:5, spent:3, variance:2}), "Below budget");
});

test("reports escape category text, protect spreadsheet cells and retain numeric differences", () => {
  const row = {budget:100, spent:100.25, variance:-0.25, outstanding:10};
  const csv = budgetCsv({...row, month:"2026-12", categories:[{...row,category:'=SUM(1,2)"'}]});
  assert.ok(csv.includes(`"'=SUM(1,2)""",100,100.25,10,-0.25,Over budget`));
  assert.ok(csv.includes("2026-12,Total,100,100.25,10,-0.25,"));
});

import { filterBudget } from "../src/lib/budgetReport.ts";
import { horizonSummary } from "../src/lib/forecastWindow.ts";

test("filtered CSV and cards reconcile without changing the full report", () => {
  const full = {month:"2026-12", categories:[
    {category:"Stock", budget:200, spent:230.1, variance:-30.1, outstanding:20},
    {category:"Stockroom", budget:0, spent:50.2, variance:-50.2, outstanding:0},
    {category:"Rent", budget:500, spent:400, variance:100, outstanding:100},
  ]};
  const filtered = filterBudget(full, " STock ", "Alerts", "name");
  assert.equal(filtered.spent, 280.3);
  assert.equal(filtered.variance, -80.3);
  assert.match(budgetCsv(filtered), /Total,200,280.3,20,-80.3/);
  assert.doesNotMatch(budgetCsv(filtered), /Rent/);
  assert.equal(filterBudget(full,"","Unpaid","unpaid").categories[0].category, "Rent");
  assert.equal(full.categories.length, 3);
});

test("horizon includes the end date and retains the earlier peak shortage", () => {
  const plan = {opening_balance:50, timeline:[
    {date:"2026-12-01",amount:80,type:"outflow",projected_balance:-30},
    {date:"2026-12-08",amount:60,type:"inflow",projected_balance:30},
    {date:"2026-12-09",amount:90,type:"outflow",projected_balance:-60},
  ]};
  assert.deepEqual(horizonSummary(plan, "2026-12-08"),{received:60,spent:80,closing:30,gap:30});
});
