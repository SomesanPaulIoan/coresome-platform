// Read only the original two verified QA accounts. Keep browser state and raw billing records out of evidence.
import {chromium} from "@playwright/test";
import {customer,logout,get} from "./phase24-3-customer.mjs";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";

const ledger=JSON.parse(readFileSync(process.argv[2],"utf8"));
const balances=JSON.parse(readFileSync(process.argv[3],"utf8"));
assert(process.argv.includes("--approved-qa"));
assert.deepEqual(balances.map(x=>x.qa).sort(),["a","b"]);
const units=value=>Math.round(Number(value)*1e8);
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results=[];
try {
  for(const {qa,available,open,reservations} of balances){
    assert.equal(open,0);
    assert.equal(reservations,0);
    const context=await browser.newContext();
    const page=await context.newPage();
    try {
      await customer(page,qa);
      const summary=await get(page,"billing/summary");
      const instances=await get(page,"instances");
      assert(instances.instances.every(i=>["TERMINATED","FAILED"].includes(i.status)));
      assert.equal(Number(summary.open_usage_usd),0);
      assert.equal(Number(summary.billable_reservation_count),0);
      const trials=ledger.filter(row=>row.qa===qa);
      assert(trials.length);
      assert(trials.every(t=>t.status==="TERMINATED"&&t.open_intervals===0));
      const spend=trials.reduce((sum,t)=>sum+units(t.internal_credit_usd),0);
      const remaining=units(summary.available_after_open_usage_usd);
      assert.equal(units(available)-spend,remaining);
      results.push({qa,available,trials:trials.length,internal_credit_used_usd:spend/1e8,
        remaining_usd:remaining/1e8,open_usage_usd:0,billable_reservations:0});
    } finally {
      await logout(page);
      await context.close();
    }
  }
  assert.equal(ledger.length,results.reduce((n,r)=>n+r.trials,0));
  console.log(JSON.stringify(results,null,2));
} finally {await browser.close();}
