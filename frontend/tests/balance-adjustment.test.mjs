import assert from "node:assert/strict";
import test from "node:test";
import { adjustmentPreview, formatBalance } from "../src/lib/balanceAdjustment.ts";
import { initialQuery, selectRecords } from "../src/lib/recordQuery.ts";

test("absolute and relative corrections preview the exact signed change", () => {
  const zero = adjustmentPreview("5000.25", "set", "0");
  assert.equal(formatBalance(zero.after), "₹0.00");
  assert.equal(formatBalance(zero.change), "−₹5,000.25");
  assert.equal(formatBalance(adjustmentPreview("0.10", "add", ".20").after), "₹0.30");
  assert.equal(formatBalance(adjustmentPreview("100000.0001", "subtract", "2").after), "₹99,998.0001");
  assert.equal(formatBalance(adjustmentPreview("10", "set", "-20").change), "−₹30.00");
  for (const input of ["", "-1", "0", "0.00001", "NaN"]) {
    assert.equal(adjustmentPreview("50", "add", input), null);
  }
});

test("balance adjustments have a separate filter even for a matching category", () => {
  const rows = [false, true].map((is_adjustment, id) => ({ id, is_adjustment,
    category: "Balance adjustment", transaction_type: "outflow", amount: 100 }));
  const run = movement => selectRecords(rows, "transactions", {
    ...initialQuery("transactions"), filters: {transaction_type: movement},
  }).map(r => r.id);
  assert.deepEqual(run("adjustment"), [1]);
  assert.deepEqual(run("outflow"), [0]);
  assert.deepEqual(run("inflow"), []);
});
