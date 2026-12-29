import test from "node:test";
import assert from "node:assert/strict";
import { selectRecords, initialQuery, expenseQuery, customerQuery } from "../src/lib/recordQuery.ts";
import { forecastWindow } from "../src/lib/forecastWindow.ts";

const rows = [
  {id: 20, transaction_date: "2026-12-04", amount: "9", category: "Transport", transaction_type: "outflow"},
  {id: 21, transaction_date: "2026-12-05", amount: "100", category: "Transport", transaction_type: "outflow", description: "Freight"},
  {id: 22, transaction_date: "2026-12-05", amount: "20.25", category: "Sales", transaction_type: "inflow"},
  {id: 23, transaction_date: "2026-10-03", amount: "31", category: "Transport", transaction_type: "outflow"},
];
const run = patch => selectRecords(rows, "transactions", {...initialQuery("transactions"), ...patch}).map(r => r.id);
test("sorts same-day ties consistently and keeps source order intact", () => {
  assert.deepEqual(run({}), [22,21,20,23]);
  assert.deepEqual(run({sort:"oldest"}), [23,20,21,22]);
  assert.deepEqual(run({sort:"highest"}), [21,23,22,20]);
  assert.deepEqual(run({sort:"lowest"}), [20,22,23,21]);
  assert.deepEqual(run({sort:"added"}), [23,22,21,20]);
  assert.deepEqual(rows.map(r=>r.id), [20,21,22,23]);
});
test("expense drill-down matches the inclusive period and combines with text search", () => {
  const query = expenseQuery("Transport", {period_start:"2026-12-04", period_end:"2026-12-05"});
  assert.deepEqual(run(query), [21,20]);
  assert.deepEqual(run({...query, search:"  FREIGHT "}), [21]);
  assert.deepEqual(run({...query, until:"2026-11-01"}), []);
});
test("payments use due dates, bills use planned amounts, accounts use opening dates", () => {
  const records = [
    { id:1, due_date:"2026-02-01", opening_date:"2026-01-01", planned_amount:200, status:"pending" },
    { id:2, due_date:"2026-01-01", opening_date:"2026-02-01", planned_amount:100, status:"received" },
  ];
  const ids = (kind, opts={})=>selectRecords(records,kind,{...initialQuery(kind), ...opts}).map(r=>r.id);
  assert.deepEqual(ids("expected-payments"), [1,2]);
  assert.deepEqual(ids("expected-payments",{filters:{status:"pending"}}), [1]);
  assert.deepEqual(ids("budgets",{sort:"highest"}), [1,2]);
  assert.deepEqual(ids("accounts"), [2,1]);
});
test("window includes boundary dates, uses last daily balance and aligns scenarios", () => {
  const plan = {opening_balance:100, timeline:[
    {date:"2027-01-01",projected_balance:200}, {date:"2027-01-01",projected_balance:50},
    {date:"2027-01-02",projected_balance:-10},
  ]};
  const original = {opening_balance:100, timeline:[{date:"2026-12-31",projected_balance:10}]};
  const data = forecastWindow("2026-12-25", 7, plan, original);
  assert.deepEqual(data.dates, ["2026-12-25","2026-12-31","2027-01-01"]);
  assert.deepEqual(data.values, [100,100,50]);
  assert.deepEqual(data.original, [100,10,10]);
  assert.deepEqual(forecastWindow("2026-12-25", 30, plan).values, [100,50,-10,-10]);
  assert.deepEqual(forecastWindow("2026-12-25", 0, {opening_balance:0,timeline:[]}).values, [0]);
});

test("Insights opens exact customer names and keeps outstanding and received invoices separate", () => {
  const invoices = [
    {id: 1, source_name: "Ganga Retail", status: "pending", due_date: "2026-12-20"},
    {id: 2, source_name: "Ganga Retail", status: "received", due_date: "2026-12-22"},
    {id: 3, source_name: "Ganga Retail East", status: "pending", due_date: "2026-12-21"},
    {id: 4, source_name: "Ganga Retail", status: "pending", due_date: "2026-12-19"},
  ];
  const ids = status => selectRecords(invoices, "expected-payments", customerQuery("Ganga Retail", status)).map(r => r.id);
  assert.deepEqual(ids("pending"), [4, 1]);
  assert.deepEqual(ids("received"), [2]);
});

import { groupBills, partialSearch } from "../src/lib/recordQuery.ts";

test("bill lookup accepts partial words across fields, rupees, dates and IDs", () => {
  const find = term => partialSearch(term, ["North Office Rent", "Property", 12500], 873, "2027-01-25");
  for (const term of [" off  reN ", "pro nort", "₹12,5", "25 jan", "#873", "25/01"]) assert.ok(find(term), term);
  assert.equal(find("office dec"), false);
  assert.equal(find("#125"), false);
  const bills = [{name:"North Office Rent",category:"Property",id:873,planned_amount:12500,due_date:"2027-01-25"}];
  assert.deepEqual(selectRecords(bills,"budgets",{...initialQuery("budgets"),search:"reN    PROP"}),bills);
});

test("group repeated bill IDs and exact copies before pagination, keep separate dates and statuses", () => {
  const bill = {id:1,name:"Shop Rent",category:"Property",planned_amount:5000,due_date:"2027-01-21",status:"planned"};
  const records = [bill,bill,{...bill,id:2,name:" SHOP   rent "},{...bill,id:3,due_date:"2027-02-21"},
    {...bill,id:4,status:"paid"},{...bill,id:5,settled_amount:2000}];
  assert.deepEqual(groupBills(records).map(g=>g.map(b=>b.id)),[[1,2],[3],[4],[5]]);
  assert.equal(groupBills(records,false).length,records.length);
});

test("workspace search matches Indian rupee amounts and names across ledgers", () => {
  for (const kind of ["accounts","transactions","expected-payments","budgets"]) {
    const records = [{id:1, name:"Patna store", amount:"100000"}, {id:2, name:"Patna market", amount:"2000.50"}];
    const search = term => selectRecords(records,kind,{...initialQuery(kind),search:term}).map(r=>r.id);
    assert.deepEqual(search("pat ₹1,00,000.00"), [1]);
    assert.deepEqual(search("₹ 2,000.50"), [2]);
    assert.deepEqual(search("#2 market"), [2]);
  }
  assert.deepEqual(run({search:"trans freight 5 dec"}),[21]);
});

test("opening a specific result never includes a different matching ID", () => {
  assert.deepEqual(run({filters:{id:"2"}}), []);
  assert.deepEqual(run({filters:{id:"20"}}), [20]);
  assert.deepEqual(run({filters:{transaction_type:"inflow"}}), [22]);
});
