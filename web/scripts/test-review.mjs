import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
function load(name) {
  const output = {};
  const code = ts.transpileModule(readFileSync(new URL("../src/"+name+".ts", import.meta.url), "utf8"), {
    compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2021}
  }).outputText;
  new Function("exports","require",code)(output,()=>({}));
  return output;
}
const {rentalMinutes} = load("rentalEstimate");
const {formatUsd} = load("api");
const now = Date.parse("2026-12-27T00:00:00Z");
const grant = (remaining_credit_usd,hours,status="ACTIVE")=>({
  remaining_credit_usd, status, expires_at:new Date(now+hours*3600000).toISOString()
});
const wallet = {
 balance_usd:6, pending_usage_usd:1, promotional_balance_usd:4,
 promotional_grants:[grant(4, 1)], available_after_open_usage_usd:9, current_spending_rate_usd:0.6
};
assert.equal(rentalMinutes(wallet,1.4,now),240); // $1 pending, only $2 more grant spend before expiry
assert.equal(rentalMinutes({...wallet,promotional_grants:[grant(2,8),grant(2,1)]},1.4,now),270);
assert.equal(rentalMinutes({...wallet,promotional_grants:[grant(4,10,"REVOKED")]},1.4,now),150);
assert.equal(rentalMinutes({...wallet,promotional_grants:[grant(4,-1)]},1.4,now),150);
assert.equal(rentalMinutes({...wallet,available_after_open_usage_usd:2},1.4,now),60);
assert.equal(rentalMinutes({...wallet,available_after_open_usage_usd:-1},1.4,now),0);
assert.equal(rentalMinutes(wallet,NaN,now),null);
for (const [amount, expected] of [[1.4,"$1.40"],[.35,"$0.35"],[1.35,"$1.35"],[0.012345,"$0.012345"],[0,"$0.00"]])
  assert.equal(formatUsd(amount,6),expected);
console.log("Rental duration and customer price display passed.");
