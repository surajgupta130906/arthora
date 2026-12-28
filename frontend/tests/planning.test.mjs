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
