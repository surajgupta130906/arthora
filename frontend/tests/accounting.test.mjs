import test from "node:test";
import assert from "node:assert/strict";
import { csvText, units, decimal, money, reviewTotals } from "../src/lib/accounting.ts";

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
