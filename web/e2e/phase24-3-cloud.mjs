// Production read-only review of the hardware-first wizard. No deploy request or saved session.
import {chromium, expect} from "@playwright/test";
import {customer, logout, get} from "./phase24-3-customer.mjs";
import assert from "node:assert/strict";
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results = [];
let stage = "login";
try {
  for (const [letter,width] of [["a",1280],["b",390]]) {
    const context = await browser.newContext({viewport:{width,height:912}});
    const page = await context.newPage();
    page.setDefaultTimeout(20000);
    try {
      await customer(page,letter);
      stage = "hardware";
      await page.goto("https://coresome.eu/deploy");
      await page.locator(".deployment-gpu-select:enabled").first().waitFor();
      const gpu = page.locator(".deployment-gpu-select:enabled").filter({hasText:/4080/i}).first();
      const label = (await gpu.locator("strong").textContent()).trim();
      assert(/4080/i.test(label) && /^[A-Za-z0-9 .()_-]{1,60}$/.test(label));
      await gpu.click();
      await page.getByRole("button",{name:"Choose environment"}).click();
      stage = "environment";
      await page.locator(".deployment-environment").filter({hasText:"Ubuntu"}).first().click();
      const quoteReady = page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?") && r.request().method()==="GET");
      await page.getByRole("button",{name:"Review deployment"}).click();
      stage = "price";
      const response = await quoteReady;
      assert(response.ok());
      const quote = await response.json();
      assert(quote.quote_signature && quote.signature_expires_at>Date.now()/1000);
      assert.equal(quote.configuration.gpu_count,1);
      const summary=page.locator(".deployment-summary");
      await expect(summary).toContainText("1 × "+label);
      await expect(summary).toContainText("Signed quote");
      await expect(summary).toContainText(quote.totals.per_hour_usd.toFixed(2));
      await expect(page.getByRole("button",{name:"Deploy instance"})).toBeVisible();
      stage = "layout";
      const overflow = await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);
      assert(!overflow);
      assert.equal((await get(page,"instances")).instances.length,0);
      results.push({width,hardware:"1 × "+label,template:quote.template_id,signed:true,
        hourly_usd:quote.totals.per_hour_usd,stopped_hourly_usd:quote.stopped_totals.per_hour_usd,overflow,jobs_submitted:0});
    } finally {
      await logout(page).catch(()=>{});
      await context.close();
    }
  }
  console.log(JSON.stringify(results,null,2));
} catch (error) {
  console.error(stage,error.name,error.stack.split("\n").filter(l=>l.includes("phase24-3-cloud.mjs:")).map(l=>l.slice(-8)));
  process.exitCode=1;
} finally {
  await browser.close();
}
