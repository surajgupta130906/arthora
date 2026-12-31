import test from "node:test";
import assert from "node:assert/strict";
import { statementPeriodIssue, statementStart, csvText, units, decimal, money, reviewTotals, restoreReferences, keepNonMoneyEdits, missingStatementFields } from "../src/lib/accounting.ts";

test("statement arithmetic preserves four decimals and Indian groupings",()=>{
  for(const v of ["0.0000","-0.0001","123456789012345.1234"]) assert.equal(decimal(units(v)),v);
  assert.equal(money("-123456.5000"),"−₹1,23,456.50");
  assert.equal(money("-0.0050"),"−₹0.005");
});
test("links and known references do not increase cash",()=>{
  const rows=[{line:2,amount:"-0.56",status:"new"},{line:3,amount:"100",status:"known"},
    {line:4,amount:"1",status:"review"},{line:5,amount:"200",status:"review"}];
  assert.equal(reviewTotals(rows,{},"500.56").undecided,2);
  assert.equal(reviewTotals(rows,{4:2,5:2},"500.56").duplicate,true);
  assert.deepEqual(reviewTotals(rows,{4:2,5:0},"500.56"),
    {additions:2,matched:1,skipped:1,undecided:0,duplicate:false,net:"199.4400",after:"700.0000"});
});
test("spreadsheet text is quoted and formula prefixes neutralised while negative amounts are numeric",()=>{
  assert.equal(csvText([['=1+1',' A, "B"','  @name',"-200.0000",'-2+1']]),
    '\uFEFF"\'=1+1"," A, ""B""","\'  @name","-200.0000","\'-2+1"\r\n');
});

test("skipping an already linked movement under another reference leaves cash unchanged",()=>{
  const rows=[{status:"review",line:2,amount:"-80"},{status:"new",line:3,amount:"500.01"}];
  assert.deepEqual(reviewTotals(rows,{2:-1},"100"),{additions:1,matched:0,skipped:1,undecided:0,
    duplicate:false,net:"500.0100",after:"600.0100"});
});

test("amount format changes keep date and text edits, dropping only the obsolete amounts",()=>{
  const edits={2:{date:"2026-12-25",category:"Sales",credit:"123"},3:{date:"2026-12-27",debit:"12"},4:{amount:"-20"}};
  assert.deepEqual(keepNonMoneyEdits(edits),{2:{date:"2026-12-25",category:"Sales"},3:{date:"2026-12-27"}});
  assert.equal(edits[2].credit,"123");
});

test("incoming rows need no manual debit and outgoing rows need no manual credit",()=>{
  const rows=[{line:2},{line:3}],edits={2:{date:"2026-12-25",credit:"12500"},3:{date:"2026-12-27",debit:"2500"}};
  assert.deepEqual(missingStatementFields(["date","debit","credit"],rows,edits),[]);
  assert.deepEqual(missingStatementFields(["reference","date","debit"],rows,{2:edits[2]}),["reference","date","debit"]);
});

test("restoring bank references preserves other edits and removes empty changes",()=>{
  const original={2:{reference:"override",amount:"80"},3:{reference:"other"},4:{date:"2026-12-25"}};
  assert.deepEqual(restoreReferences(original,[2,3]),{2:{amount:"80"},4:{date:"2026-12-25"}});
  assert.equal(original[2].reference,"override");
});

test("conflicts block confirmation and exclusions do not affect cash",()=>{
  const rows=[{status:"conflict",line:2,amount:"100"},{status:"new",line:3,amount:"-20"}];
  assert.equal(reviewTotals(rows,{},"500").undecided,1);
  rows[0].status="excluded";
  assert.deepEqual(reviewTotals(rows,{},"500"),{additions:1,matched:0,skipped:1,undecided:0,
    duplicate:false,net:"-20.0000",after:"480.0000"});
});

test("Zoho date shortcuts respect opening day, year boundaries and inclusive limits",()=>{
  assert.equal(statementStart("2027-01-02",7,"2026-01-01"),"2026-12-27");
  assert.equal(statementStart("2026-12-31",30,"2026-12-26"),"2026-12-26");
  const issue=(start,end)=>statementPeriodIssue(start,end,"2026-12-31","2026-11-01");
  assert.equal(issue("2026-12-01","2026-12-31"),"");
  assert.match(issue("2026-11-30","2026-12-31"),/31 days/);
  assert.match(issue("2026-10-31","2026-11-01"),/opening/);
  assert.match(issue("2026-12-31","2027-01-01"),/today/);
  assert.match(issue("2026-12-31","2026-12-30"),/start date/);
});
