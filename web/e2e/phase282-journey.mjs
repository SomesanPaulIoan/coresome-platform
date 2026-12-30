// Read-only journey on the real QA account. Candidate mode locally supplies only the built
// browser bundle. No session data or API payloads are exported. No provisioning permitted.
import {chromium,firefox,webkit,expect} from "@playwright/test";
import {lookup} from "node:dns/promises";
import {customer,logout} from "./phase24-3-customer.mjs";
import {readFileSync,mkdirSync,writeFileSync,existsSync} from "node:fs";
import {join,resolve} from "node:path";
import assert from "node:assert/strict";
const [, ,out,mode,engine="chrome"]=process.argv;
assert(["before","candidate","production"].includes(mode));
assert(["chrome","firefox","webkit"].includes(engine));
mkdirSync(out,{mode:0o700});
const addr=process.env.CORESOME_CHROME_HOST_RESOLVER;
assert(/^\d{1,3}(\.\d{1,3}){3}$/.test(addr));
if(engine!=="chrome")assert.equal((await lookup("coresome.eu",{family:4})).address,addr);
const browser=engine==="chrome"?await chromium.launch({channel:"chrome",args:["--disable-gpu","--host-resolver-rules=MAP coresome.eu "+addr]}):await ({firefox,webkit})[engine].launch();
const context=await browser.newContext({viewport:{width:1600,height:1040}});
const page=await context.newPage();
const origin="https://coresome.eu", root=resolve("web/dist");
const report={mode,engine,version:browser.version(),views:[],specialists:[],audit:[],errors:[],provisionRequests:0};
const before=mode==="before";
const body=page.locator(".app-journey .app-page-container");
const path=n=>join(out,n+".png");
const style=".app-header,.app-sidebar,.sidebar{visibility:hidden!important}";
const shot=async(el,file)=>el.screenshot({path:path(file),style,animations:"disabled",timeout:35000});
page.setDefaultTimeout(75000);
const write=()=>writeFileSync(join(out,"journey.json"),JSON.stringify(report,null,2));
async function check(where,width,theme){
  await page.setViewportSize({width,height:width>1200?1020:880});
  if(await page.evaluate(()=>document.documentElement.dataset.theme)!==theme)
    await page.locator(".app-header .theme-toggle").click();
  await page.waitForTimeout(330);
  await body.evaluate(async root=>{for(const img of root.querySelectorAll("img")){img.loading="eager";await img.decode()}});
  const audit=await body.evaluate(r=>{
    const cards=[...r.querySelectorAll(".image-hardware")].map(e=>e.getBoundingClientRect());
    const sizes=cards.map(a=>[a.x,a.y,a.width,a.height].map(Math.round));
    const cols=cards.filter(k=>Math.abs(k.y-cards[0].y)<2).length;
    return {theme:document.documentElement.dataset.theme,overflow:document.documentElement.scrollWidth>innerWidth||r.scrollWidth>r.clientWidth+1,
      cols,sizes,content:r.clientWidth,clipped:[...r.querySelectorAll('button,a,h2,h3,span,dd')].filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+2&&e.getBoundingClientRect().height>0).map(e=>e.className).slice(0,8)};
  });
  report.views.push({where,width,...audit});write();
  if(!before){
    assert.equal(audit.theme,theme);assert(!audit.overflow);assert.deepEqual(audit.clipped,[]);
    if(where==="entry")assert.equal(audit.cols,audit.content<=510?1:audit.content<=1000?2:4);
  }
  if(width===1600||width===390||width===1024||width===320)
    await shot(body,where+"-"+theme+"-"+width);
  if(!before&&[1600,390].includes(width)){
    const violations=await page.evaluate(async()=>{
      const a=await window.axe.run(document.querySelector(".app-journey"),{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}});
      return a.violations.map(v=>[v.id,v.nodes.slice(0,5).map(n=>n.target)]);
    });
    report.audit.push({where,width,theme,violations});write();
  }
}
try{
 await customer(page,"a");
 await page.route("**/api/v1/instances",r=>{
   if(r.request().method()==="POST"){report.provisionRequests++;return r.abort();}
   return r.continue();
 });
 if(!before)await page.addInitScript({path:process.env.AXE_CORE});
 if(mode==="candidate"){
   await page.route(origin+"/apps/image",r=>r.fulfill({path:join(root,"index.html"),contentType:"text/html"}));
   await page.route(/^https:\/\/coresome\.eu\/(assets|studio282)\//,r=>{
     const local=resolve(root,"."+new URL(r.request().url()).pathname);
     return local.startsWith(root+"/")&&existsSync(local)?r.fulfill({path:local}):r.continue();
   });
 }
 page.on("pageerror",e=>report.errors.push(e.name));
 await page.goto(origin+"/apps/image");
 await expect(page.locator(".image-hardware")).toHaveCount(4,{timeout:45000});
 const cards=page.locator(".image-hardware-list");
 const review=page.locator(".image-hardware").filter({hasText:"RTX 5080"});
 await expect(review.getByRole("link",{name:/^Review/})).toBeVisible({timeout:50000});
 const widths=before?[1600,390]:[1600,1366,1120,1024,820,768,600,390,320];
 for(const w of widths)for(const t of before?["dark"]:["dark","light"])await check("entry",w,t);
 await page.setViewportSize({width:1600,height:1040});
 await shot(cards,"hardware");
 if(!before){
   await shot(page.locator(".is-catalog"),"models");
   for(const pick of await page.locator(".is-portfolio button").all())await pick.click();
   await page.getByText("Compare 2 packages").click();
   await shot(page.getByRole("dialog"),"package");
   await page.locator(".is-package").nth(1).click();
 }
 const link=review.getByRole("link",{name:/^Review/});
 await expect(link).toBeVisible({timeout:50000});
 const chosen=await link.getAttribute("href");
 const destinations=await page.locator('.apps-models a[href^="/apps/image/"]').evaluateAll(els=>[...new Set(els.map(a=>a.getAttribute("href")))]);
 await link.click();
 await expect(page.locator(".image-terms input")).toBeVisible({timeout:70000});
 await expect(page.locator(".review-summary h2")).toHaveText("Coresome Image Studio");
 assert.equal(new URL(page.url()).searchParams.get("selection"),new URL(chosen,origin).searchParams.get("selection"));
 const start=page.locator(".review-total .button").filter({hasText:/Launch/});
 await expect(start).toBeDisabled();
 for(const w of widths)for(const t of before?["dark"]:["dark","light"])await check("review",w,t);
 if(!before){
  await page.setViewportSize({width:1366,height:900});
  await page.locator(".image-terms input").check();
  await expect(start).toBeEnabled({timeout:50000});
  if(mode==="candidate"){
   // Browser-only price drift, verified with a hard POST guard above.
   await page.route("**/api/v1/public/pricing/quote?*",async r=>{
     const res=await r.fetch(),q=await res.json();q.totals.per_hour_usd+=.01;
     return r.fulfill({response:res,json:q});
   },{times:1});
   await start.click();
   await expect(page.getByText(/package changed.*refreshed/i)).toBeVisible();
   assert.equal(report.provisionRequests,0);report.requoteGuard=true;
  }
  if(mode==="production"){
   // Inject one client-side availability change after live quotes and screenshots.
   // No scheduler capacity changes and no deployment POST are permitted in this test.
   let denied=false;
   await page.route("**/api/v1/public/pricing/quote?*",r=>{
     denied=true;
     return r.fulfill({status:409,json:{code:"NO_CAPACITY",message:"This package is no longer available."}});
   },{times:1});
   await start.click();
   await expect(page.locator(".image-terms input")).not.toBeChecked({timeout:40000});
   await expect(start).toBeDisabled({timeout:40000});
   assert(denied&&!report.provisionRequests);
   report.simulatedCapacityConflict=true;
  }
  for(const href of destinations){
   if(await page.locator(".apps-review>a").count())await page.locator(".apps-review>a").first().click();
   await expect(page.locator(".is-landing")).toBeVisible({timeout:60000});
   await page.locator('.apps-models a[href="'+href+'"]').first().click();
   await expect(page.getByRole("heading",{name:"Choose a setup"})).toBeVisible({timeout:60000});
   assert(new URL(page.url()).pathname===href);
   report.specialists.push(href);
   await page.locator('a[href="/apps/image"]').first().click();
   await expect(page.locator(".is-landing")).toBeVisible({timeout:60000});
  }
 }
 assert(!report.errors.length&&!report.provisionRequests);
 if(!before){
   assert.equal(report.specialists.length,5);
   assert(report.audit.every(row=>!row.violations.length));
 }
 report.success=true;write();
} catch(e){
 console.log("Review stopped",e.name,e.stack?.split("\n").filter(l=>l.includes("phase282-journey")).map(l=>l.slice(-10)));
 if(await body.count())await shot(body,"inspection").catch(()=>{});
 process.exitCode=1;
}finally{await logout(page).catch(()=>{report.logoutFailed=true;});write();await browser.close()}
