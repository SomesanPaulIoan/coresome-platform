// Test candidate static assets against the real public catalog and signed pricing.
// Optional designated QA sign-in uses production's login page. No deployments, traces or private screenshots.
import {chromium,expect} from "@playwright/test";
import {customer,logout,get} from "./phase24-3-customer.mjs";
import {mkdirSync,statSync,existsSync} from "node:fs";
import {resolve,sep} from "node:path";
import assert from "node:assert/strict";
const out=process.argv[2], auth=process.argv.includes("--customers");
const live=process.argv.includes("--live");
const studio=process.argv.includes("--studio");
if(studio)assert(live&&auth);
const root=resolve("web/dist"), origin="https://coresome.eu";
mkdirSync(out,{recursive:true});
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results=[];
let stage="login";
try{
  for(const [letter,width] of [["a",1440],["b",390]]){
    const context=await browser.newContext({viewport:{width,height:960},serviceWorkers:"block"});
    const page=await context.newPage();
    page.setDefaultTimeout(30000);
    page.on("response",response=>{
      const path=new URL(response.url()).pathname;
      if(response.status()>=400 && path.startsWith("/api/v1/public/"))console.error("catalog request",path.split("/").slice(0,5).join("/"),response.status());
    });
    try {
      let before;
      const snapshot=async()=> (await get(page,"instances")).instances.map(i=>[i.id,i.status]).sort();
      if(auth){
        await customer(page,letter);
        before=await snapshot();
      } else if(!live) {
        await page.goto(origin+"/apps/video");
        await expect(page.locator("main h1")).toBeVisible();
        await expect(page.locator('.creator-tiers article')).toHaveCount(2,{timeout:35000});
        await page.screenshot({path:out+"/before-"+width+".png",fullPage:true});
      }
      stage="load candidate";
      await page.route("**/*",route=>{
        const req=route.request(), url=new URL(req.url()), path=url.pathname;
        if(url.origin!==origin)return route.abort();
        if(path.startsWith("/api/")){
          const allowed=req.method()==="GET"||auth&&req.method()==="POST"&&
            ["/api/v1/instance-names","/api/v1/auth/logout"].includes(path);
          return allowed?route.continue():route.abort();
        }
        if(live)return route.continue();
        const file=resolve(root,path.slice(1));
        if(file.startsWith(root+sep)&&existsSync(file)&&statSync(file).isFile())return route.fulfill({path:file});
        return route.fulfill({path:root+"/index.html"});
      });
      const open=()=>page.goto(origin+"/apps/video");
      const cards=page.locator(".creator-tiers article");
      await open();
      await expect(cards).toHaveCount(2,{timeout:16000});
      await expect(cards.locator("h2")).toHaveText(["Creator Studio Essential","Creator Studio Pro"]);
      await page.evaluate(()=>Promise.all(Array.from(document.querySelectorAll(".tier-art"),i=>i.decode())));
      const [a,b]=await cards.evaluateAll(rows=>rows.map(r=>r.getBoundingClientRect()));
      assert(width>850?Math.abs(a.y-b.y)<2:b.y>a.bottom);
      if(!auth)await page.screenshot({path:out+"/after-"+width+".png",fullPage:true});
      for(const index of [0,1]){
        const card=cards.nth(index);
        const select=card.locator("select");
        await expect(select).toBeVisible();
        const choices=await select.locator("option").evaluateAll(options=>options.map(o=>({title:o.textContent,disabled:o.disabled,value:o.value})));
        assert(choices.length);
        for(const row of choices){
          if(row.disabled){results.push({width,tier:index,occupied:true});continue;}
          stage="check selection "+width+" "+row.title.split(" · ")[0];
          if (!await select.evaluate((element,key)=>Array.from(element.options).some(o=>o.value===key&&!o.disabled),row.value)) {
            results.push({width,tier:index,availability_changed:true});continue;
          }
          await select.selectOption(row.value);
          const price=await card.locator(".tier-price strong").innerText();
          assert(row.title.includes(price));
          const model=await card.locator(".tier-copy > strong").innerText();
          const details=(await card.locator("details").allTextContents()).filter(t=>t.includes(" fps"));
          assert(details.length>0&&details.some(d=>d.includes(" fps")));
          assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
          const heading=row.title.split(" · ")[0];
          if(studio&&["1 × RTX 4080 SUPER","1 × RTX 5080","1 × RTX 4090","4 × RTX 4090","5 × RTX 5080"].includes(heading)
             &&(index===0||model.includes("T2V-A14B"))){
            await expect(card).toContainText("Instrumental music");
            await expect(card).toContainText("Sound effects");
            if(index===1){
              assert(model.includes("I2V-A14B")&&model.includes("TI2V 5B")&&details.length===3);
              await expect(card).toContainText("Switch models in this rental");
            }
            await page.locator(".creator-tiers").screenshot({path:out+"/studio-"+width+"-"+heading.replace(/[^0-9A-Z]/g,"")+".png"});
          }
          stage="quote "+width+" "+heading+" "+model;
          const pending=page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&r.request().method()==="GET");
          await card.getByRole("link",{name:/Review signed quote/}).click();
          const response=await pending;assert(response.ok());
          const q=await response.json();
          assert(q.quote_signature&&q.signature_expires_at>Date.now()/1000);
          assert.equal(q.totals.per_hour_usd,Number(price.replace(/[^0-9.]/g,"")));
          await expect(page.locator(".review-summary h3")).toHaveText(heading);
          await expect(page.locator(".apps-review-price strong")).toContainText(q.totals.per_hour_usd.toFixed(2));
          if(studio && model.includes(" + "))for(const name of model.split(" + "))
            await expect(page.locator(".review-summary")).toContainText(name);
          if(auth)await expect(page.getByRole("button",{name:/Launch workspace/})).toBeEnabled({timeout:15000});
          results.push({width,tier:index,model,hardware:heading,signed:true,rate:q.totals.per_hour_usd,package:{cpu:q.configuration.vcpus,ram_mb:q.configuration.memory_mb,storage_gb:q.configuration.storage_gb}});
          await page.goBack();await expect(cards).toHaveCount(2,{timeout:16000});
        }
      }
      if(auth)assert.deepEqual(await snapshot(),before);
    }finally{
      if(auth)await logout(page);
      await context.close();
    }
  }
  console.log(JSON.stringify({candidate_bundle:!live,production_backend:true,authenticated:auth,submitted:0,results},null,2));
}catch(e){
  console.error(stage,e.name,e.stack.split("\n").filter(l=>l.includes("phase25-catalog.mjs:")).map(l=>l.slice(-10)));
  process.exitCode=1;
}finally{await browser.close();}
