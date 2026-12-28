// Production-only negative test. Run only on empty dedicated QA accounts before funding.
import {chromium, expect} from "@playwright/test";
import {customer, logout, get} from "./phase24-3-customer.mjs";
import assert from "node:assert/strict";

const site = "https://coresome.eu";
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results = [];
let stage = "login";
async function empty(page) {
  const billing = await get(page, "billing/summary");
  assert.equal((await get(page, "instances")).instances.length, 0);
  assert.equal(billing.balance_usd, 0);
  assert.equal(billing.available_after_open_usage_usd, 0);
  assert.equal(billing.open_usage_usd, 0);
  assert(!billing.billable_reservation_count);
}
try {
  assert(process.argv.includes("--verify-empty-qa-reserve"));
  for (const [letter,width,category,model,hardware,price] of [
    ["a",1440,"llm","vllm-qwen3-32b-awq","2 × RTX 4080 SUPER",0.40],
    ["b",390,"training","finetune-qwen3-0.6b-pytorch","1 × RTX 4080 SUPER",0.20],
  ]) {
    const context = await browser.newContext({viewport:{width,height:912}});
    const page = await context.newPage();
    page.setDefaultTimeout(25000);
    try {
      await customer(page,letter);
      stage = "initial credit and ownership";
      await empty(page);
      stage = "Apps selection";
      await page.goto(site+"/apps");
      await page.locator('main a[href="/apps/'+category+'"]').first().click();
      await page.locator('main a[href="/apps/'+category+'/'+model+'"]').first().click();
      const radio = page.locator(".compare-row").filter({hasText:hardware}).getByRole("radio").first();
      await radio.check();
      stage = "quote";
      const pending = page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?") && r.request().method()==="GET");
      await page.getByRole("link",{name:/Continue to deployment/}).click();
      const quote = await (await pending).json();
      assert(quote.quote_signature && quote.signature_expires_at>Date.now()/1000);
      assert.equal(quote.totals.per_hour_usd,price);
      await expect(page.locator(".review-summary h3")).toHaveText(hardware);
      const launch = page.getByRole("button",{name:/Launch application/});
      await expect(launch).toBeEnabled();
      stage = "pre-submit credit";
      await empty(page);
      stage = "reserve enforcement";
      const decision = page.waitForResponse(r=>r.url()===site+"/api/v1/instances" && r.request().method()==="POST");
      await launch.click();
      const response = await decision;
      const body = response.request().postDataJSON();
      assert.equal(body.expected_quote_signature,quote.quote_signature);
      assert.equal(body.model_id,model);
      assert.equal(response.status(),402);
      const error = await response.json();
      assert.equal(error.error,"INSUFFICIENT_SERVICE_CREDIT");
      assert.equal(error.spendable_credit_usd,"0.00");
      assert(Number(error.minimum_reserve_usd) >= price);
      await expect(page.locator(".form-error")).toContainText("minimum runtime reserve of USD " + error.minimum_reserve_usd);
      await expect(page.locator(".form-error")).toContainText("USD 0.00 in spendable credit");
      await empty(page);
      assert(!await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1));
      results.push({account:letter.toUpperCase(),width,model,hardware,hourly_usd:price,signed:true,
        http_status:402,code:error.error,minimum_reserve_usd:error.minimum_reserve_usd,
        spendable_credit_usd:error.spendable_credit_usd,visible_error:true,reservations:0,open_usage_usd:0});
    } finally {
      await logout(page);
      await context.close();
    }
  }
  console.log(JSON.stringify({checked:new Date().toISOString(),production_https:true,results},null,2));
} catch (error) {
  console.error(stage,error.name,error.stack?.split("\n").filter(l=>l.includes("phase24-3-reserve.mjs:")).map(l=>l.slice(-9)));
  process.exitCode = 1;
} finally {
  await browser.close();
}
