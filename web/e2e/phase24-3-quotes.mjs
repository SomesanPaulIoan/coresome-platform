import {chromium,expect} from "@playwright/test";
import {customer,logout,get} from "./phase24-3-customer.mjs";
import assert from "node:assert/strict";
const site="https://coresome.eu";
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const result=[];
let stage="login";
try{
for(const [letter, width] of [["a",1440],["b",390]]){
 const context=await browser.newContext({viewport:{width,height:912}});
 const page=await context.newPage();page.setDefaultTimeout(35000);
 try{
 await customer(page,letter);
 const checks=[];
 for(const [category,model,hardware] of [
  ["llm","vllm-qwen3-32b-awq","2 × RTX 4080 SUPER"],["training","finetune-qwen3-0.6b-pytorch","1 × RTX 4080 SUPER"],["video","comfyui-video-wan22-t2v-a14b-fp8","4 × RTX 4090"]]){
 stage=category+" choose";await page.goto(site+"/apps");
 await page.locator('main a[href="/apps/'+category+'"]').first().click();
 await page.locator('main a[href="/apps/'+category+'/'+model+'"]').first().click();
 const setup=page.locator(".compare-row").filter({hasText:hardware});
 const radio=setup.getByRole("radio").first();await expect(radio).toBeVisible({timeout:15000});
 if(!await radio.isEnabled()){checks.push({model,hardware,available:false});continue}
 await radio.check();stage=category+" review";
 const pending=page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&r.request().method()==="GET");
 await page.getByRole("link",{name:/Continue to deployment/}).click();
 const response=await pending;assert(response.ok());const quote=await response.json();
 assert(quote.quote_signature&&quote.signature_expires_at>Date.now()/1000);
 await expect(page.locator(".review-summary h3")).toHaveText(hardware);
 const launch=page.getByRole("button",{name:/Launch application/});await expect(launch).toBeVisible();
 await expect(page.locator(".apps-review-price strong")).toContainText(quote.totals.per_hour_usd.toFixed(2));
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);
 assert(!overflow);checks.push({model,hardware,available:true,signed:true,rate:quote.totals.per_hour_usd,overflow});
 }
 const instances=await get(page,"instances");assert.equal(instances.instances.length,0);
 result.push({width,checks,jobs_submitted:0});
 }finally{await logout(page).catch(()=>{});await context.close()}
}
console.log(JSON.stringify(result,null,2))
}catch(e){console.error(stage,e.name,e.stack.split("\n").filter(l=>l.includes("phase24-3-quotes.mjs:")).map(l=>l.slice(-8)));process.exitCode=1}
finally{await browser.close()}
