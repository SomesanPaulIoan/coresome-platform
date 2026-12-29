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
      await expect(cards).toHaveCount(2,{timeout:45000});
      await expect(cards.locator("h2")).toHaveText(["Creator Studio Essential","Creator Studio Pro"]);
      await page.evaluate(()=>Promise.all(Array.from(document.querySelectorAll(".tier-art img"),i=>i.decode())));
      const [a,b]=await cards.evaluateAll(rows=>rows.map(r=>r.getBoundingClientRect()));
      assert(width>850?Math.abs(a.y-b.y)<2:b.y>a.bottom);
      const matrix=[
        [["1 × RTX 4080 SUPER",0.20],["1 × RTX 5080",0.27],["1 × RTX 4090",0.35]],
        [["5 × RTX 5080",1.35],["4 × RTX 4090",1.40]],
      ];
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      const area=page.locator(".creator-tiers");
      await page.evaluate(()=>document.fonts.ready);
      // Capture only the catalog, with no identity, wallet, cookies or private navigation.
      await page.setViewportSize({width,height:width>850?1080:2100});
      await page.evaluate(()=>window.scrollTo(0,0));
      await area.screenshot({path:out+"/studio-"+width+".png"});
      const buttons=await area.locator(".studio-action .button").evaluateAll(els=>els.map(e=>e.getBoundingClientRect().y));
      if(width>850)assert(Math.abs(buttons[0]-buttons[1])<2);
      for(const index of [0,1]){
        const card=cards.nth(index);
        const picker=card.locator(".studio-picker");
        await expect(picker.locator(".studio-device")).toHaveText(matrix[index].map(([label])=>label));
        await expect(picker.locator(".studio-rate")).toHaveText(matrix[index].map(([,rate])=>"$"+rate.toFixed(2)+"/hr"));
        await expect(card).toContainText("From $"+matrix[index][0][1].toFixed(2)+"/hr");
        await expect(card).not.toContainText("Review signed quote");
        await expect(card).not.toContainText("image-to-video configuration");
        await expect(card).toContainText("ACE-Step music");
        await expect(card).toContainText("Environmental sound synthesis");
        await expect(card).toContainText("Narration in five languages");
        for(const [heading,rate] of matrix[index]){
          stage="check selection "+width+" "+heading;
          const radio=picker.getByRole("radio",{name:new RegExp(heading)});
          await expect(radio).toHaveCount(1);
          const model=await radio.getAttribute("data-models");
          assert(model.includes("TI2V 5B")&&model.split(" + ").length===(index?3:1));
          if(index) assert(model.includes("I2V-A14B")&&model.includes("T2V-A14B"));
          if(await radio.isDisabled()){
            const row=picker.locator("label").filter({hasText:heading});
            await expect(row).toContainText("Unavailable");
            const reason=row.locator(".studio-disabled-reason");
            await expect(reason).toBeVisible();
            await expect(reason).not.toHaveText(/GPU-[0-9a-f]{8}|rig[0-9]|^$/i);
            results.push({width,tier:index,hardware:heading,rate,occupied:true});continue;
          }
          await radio.check();
          await expect(card.locator(".tier-price strong")).toHaveText("$"+rate.toFixed(2)+"/hr");
          await expect(card.locator(".studio-specs > div")).toHaveCount(index?3:1);
          if(!studio){
            if(auth)await expect(card.getByRole("button",{name:"Creator Studio access required"})).toBeDisabled({timeout:15000});
            else await expect(card.getByRole("link",{name:/Sign in to launch/})).toBeVisible();
            results.push({width,tier:index,hardware:heading,rate,restricted:true});continue;
          }
          stage="quote "+width+" "+heading;
          const pending=page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&r.request().method()==="GET");
          await card.getByRole("link",{name:/Launch Creator Studio/}).click();
          const response=await pending;assert(response.ok());
          const q=await response.json();
          assert(q.quote_signature&&q.signature_expires_at>Date.now()/1000);
          assert.equal(q.totals.per_hour_usd,rate);
          assert.equal(q.configuration.gpu_count+" × "+q.gpu_model.replace(/^NVIDIA GeForce /,""),heading);
          await expect(page.locator(".review-summary h3")).toHaveText(heading);
          await expect(page.locator(".apps-review-price strong")).toContainText(rate.toFixed(2));
          for(const name of model.split(" + ")) await expect(page.locator(".review-summary")).toContainText(name);
          await expect(page.getByRole("button",{name:/Confirm and launch/})).toBeEnabled({timeout:20000});
          if(!results.some(row=>row.signed&&row.width===width&&row.tier===index)){
            await page.locator(".review-summary").screenshot({path:out+"/summary-"+width+"-"+index+".png"});
          }
          results.push({width,tier:index,model,hardware:heading,signed:true,rate,package:{cpu:q.configuration.vcpus,ram_mb:q.configuration.memory_mb,storage_gb:q.configuration.storage_gb}});
          await page.goBack();await expect(cards).toHaveCount(2,{timeout:45000});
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
