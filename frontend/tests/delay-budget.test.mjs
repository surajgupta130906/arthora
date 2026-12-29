import test from "node:test";
import assert from "node:assert/strict";
import { optionsFor, projectBudget } from "../src/lib/delayBudget.ts";

const start = "2026-12-29";
const bill = (day, amount, id=-1) => ({date:day, type:"outflow", event_id:id, name:"Rent",amount});
const receipt = (day, amount, id=1) => ({date:day, type:"inflow", event_id:id, name:"Koshi",amount});
const sample = {as_of:start, opening_balance:"20000",timeline:[
  receipt("2027-01-01",80000), bill("2027-01-02",60000),bill("2027-01-04",20000,-2),
]};
const impact = {1:{scheduled:"2027-01-01",arrival:"2027-01-08"}};
const plan = {timing:"estimated",due:start,cost:"",reserve:"",months:1};
test("estimated receipts expose the first shortfall, peak gap and recovery, without mutating the timeline",()=>{
  const original = structuredClone(sample);
  const r = projectBudget(sample,impact,plan);
  assert.equal(r.onTime,20000);
  assert.equal(r.limit,0);
  assert.equal(r.delayed.first.date,"2027-01-02");
  assert.equal(r.delayed.first.planned,-40000);
  assert.equal(r.delayed.gap,60000);
  assert.equal(r.delayed.recovery.date,"2027-01-08");
  assert.equal(r.shifted[0].name,"Koshi");
  assert.deepEqual(sample,original);
});
test("a proposed expense checks future commitments and preserves the requested reserve",()=>{
  const proposal = {...plan, cost:"15000",reserve:"5000"};
  const r = projectBudget(sample,impact,proposal);
  assert.equal(r.onTime,15000);
  assert.equal(r.later,"2027-01-08");
  assert.equal(r.planned.gap,75000);
  const moved = projectBudget(sample,impact,{...proposal,due:r.later});
  assert.equal(moved.firstBreach,undefined);
  assert.equal(moved.limit,15000);
  assert.equal(moved.earlier.date,"2027-01-02");
  assert.equal(projectBudget(sample,impact,{...proposal,cost:"15000.01"}).later,undefined);
});
test("a temporary rise above zero cannot justify spending before a later gap",()=>{
  const f = {as_of:start, opening_balance:0,timeline:[
    receipt("2027-01-02",5000),bill("2027-01-04",4500),receipt("2027-01-05",5000,2)]};
  const r=projectBudget(f,{}, {...plan,timing:"scheduled",cost:"1000"});
  assert.equal(r.later,"2027-01-05");
  assert.equal(r.planned.recovery.date,"2027-01-02");
});
test("monthly limits use each occurrence and restore the original day after February",()=>{
  const f = {as_of:start,opening_balance:"100.00",timeline:[]};
  const r=projectBudget(f,{}, {...plan,due:"2027-01-31",cost:"33.34",months:3});
  assert.equal(r.limit,33.33);
  assert.deepEqual(r.points.map(p=>p.date),[start,"2027-01-31","2027-02-28","2027-03-31"]);
  assert.equal(r.firstBreach.date,"2027-03-31");
  assert.equal(r.planned.gap,0.02);
  assert.equal(r.later,undefined);
  const constrained=projectBudget({...f,timeline:[receipt("2027-03-01",900)]},{},{...plan,due:"2027-01-31",months:3});
  assert.equal(constrained.limit,50);
});
test("editing replaces only the old bill and retains receipts with the same numeric ID",()=>{
  const f = {as_of:start,opening_balance:0,timeline:[receipt(start,"2500.85"),bill(start,"2000.15"),bill(start,100,-2)]};
  const r=projectBudget(f,{}, {...plan,timing:"scheduled",cost:"2400.8500"},1);
  assert.equal(r.limit,2400.85);
  assert.equal(r.planned.low,0);
  assert.equal(r.planned.first,undefined);
  assert.equal(projectBudget(f,{},plan).limit,400.70);
});
test("short histories support fixed scenarios for one or several receipts",()=>{
  assert.equal(optionsFor(sample).initial,"fortnight");
  assert.equal(optionsFor(sample,impact).initial,"estimated");
  assert.deepEqual(optionsFor({...sample,timeline:[]}).choices,["scheduled"]);
  const f={...sample,timeline:[...sample.timeline,receipt(start,10000,2)]};
  assert.equal(projectBudget(f,impact,plan).delayed.gap,50000);
  for(const [timing,day] of [["week","2027-01-08"],["fortnight","2027-01-16"],["severe","2027-04-01"]]){
    const r=projectBudget(f,impact,{...plan,timing});
    assert.equal(r.delayed.gap,60000);
    assert.equal(r.delayed.recovery.date,day);
    assert.equal(r.shifted.length,2);
    assert.equal(r.points.at(-1).planned,30000);
  }
});
test("invalid draft fields cannot produce a budget suggestion",()=>{
  for (const patch of [{due:"2027-02-29"},{cost:"0.001"},{cost:"-1"},{reserve:"-12"},{months:13},{months:1.5},{cost:"9999999999999999"}]) {
    assert.equal(projectBudget(sample,impact,{...plan,...patch}),undefined);
  }
});
test("a suggested later start still covers every monthly payment and the reserve",()=>{
  const draft={...plan,cost:"5000",months:3,reserve:"5000"};
  const r=projectBudget(sample,impact,draft);
  assert.equal(r.later,"2027-01-08");
  const adjusted=projectBudget(sample,impact,{...draft,due:r.later});
  assert.equal(adjusted.limit,5000);
  assert.equal(adjusted.firstBreach,undefined);
  assert.equal(adjusted.planned.low,-60000);
  assert.equal(adjusted.limitingDate,"2027-03-08");
});
