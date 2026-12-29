import assert from "node:assert/strict";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

// No submissions, clipboard writes, payments, invitation actions or authenticated calls.
const base = new URL(process.env.CORESOME_E2E_URL ?? "http://127.0.0.1:4262");
const out = process.env.REFINEMENT_EVIDENCE;
if (out) await mkdir(out, { recursive:true });
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results = { packages:[], interests:[], scans:[], shareLinks:0, errors:[] };
try {
  const page = await browser.newPage({ reducedMotion:"reduce",viewport:{width:1440,height:960} });
  page.setDefaultTimeout(15000);
  page.on("pageerror", e=>results.errors.push(e.name));
  page.on("request", r=>{
    if (r.url().endsWith("/interaction") || (r.method()==="POST" && r.url().includes("/early-access"))) results.errors.push("Unexpected write");
  });
  const visit = async path=>{
    const response=await page.goto(new URL(path,base).href,{waitUntil:"domcontentloaded"});
    assert.equal(response.status(),200,path);
    await page.locator("main h1").first().waitFor();
    await page.evaluate(()=>document.fonts.ready);
  };
  const get=async path=>(await page.request.get(new URL("/api/v1/public/"+path,base).href)).json();
  const screenshot=async name=>{if(out) await page.screenshot({path:out+"/"+name+".png",fullPage:true});};
  const scan=async name=>{
    if(!process.env.AXE_SOURCE)return;
    await page.evaluate(await readFile(process.env.AXE_SOURCE,"utf8"));
    const issues=await page.evaluate(async()=> (await window.axe.run()).violations.map(v=>[v.id,v.nodes.map(n=>n.target[0])]));
    assert.deepEqual(issues,[],name);
    results.scans.push(name);
  };
  if(base.hostname==="127.0.0.1"){
    const mobile=await browser.newPage({viewport:{width:412,height:823},deviceScaleFactor:1.75,isMobile:true});
    let releaseFonts;
    const ready=new Promise(resolve=>{releaseFonts=resolve;});
    await mobile.route("**/*.woff2",async route=>{await ready;await route.continue();});
    await mobile.goto(new URL("/gpu-cloud",base).href,{waitUntil:"domcontentloaded"});
    const rates=mobile.locator(".home-rates");
    await rates.getByText("RTX 5080",{exact:true}).waitFor();
    const before=(await rates.boundingBox()).y;
    releaseFonts();
    await mobile.evaluate(()=>document.fonts.ready);
    const after=(await rates.boundingBox()).y;
    assert(Math.abs(after-before)<3,"Price list jumped while loading fonts");
    results.rateTableShiftPx=Math.abs(after-before);
    await mobile.close();
  }
  const pricing=await get("pricing"), studio=await get("models?view=studio");
  const wan=studio.models.find(m=>m.id==="comfyui-video-wan22-t2v-a14b-fp8");
  assert.equal(wan.qualification_state,"qualified");
  for (const [model,count,vram] of [["RTX 4090",4,24],["RTX 5080",5,16]]) {
    const name="NVIDIA GeForce "+model;
    const c=wan.configurations.find(c=>c.gpu_model===name && c.gpu_count===count && c.creative_workspace?.studio_package);
    const rate=pricing.models.find(m=>m.model===name);
    assert.equal(rate.currency,"USD");
    assert.equal((count*rate.gpu_hour_usd).toFixed(2),c.hourly_usd.toFixed(2));
    results.packages.push({model,count,perGpuUsd:rate.gpu_hour_usd,totalUsd:c.hourly_usd,nominalGiB:vram,
      cpu:c.included_vcpus,ramGiB:c.included_memory_gib,storageGiB:c.included_storage_gib});
    for(const path of ["/","/gpu-cloud"]){
      await visit(path);
      const card=page.locator(".multi-examples>div").filter({hasText:count+" × "+model});
      await card.locator("b").filter({hasText:"$"+c.hourly_usd.toFixed(2)}).waitFor();
      const text=await card.innerText();
      assert(text.includes("$"+c.hourly_usd.toFixed(2)));
      assert(text.includes(vram+" GiB per GPU · "+vram*count+" GiB distributed VRAM"));
      assert(text.includes(c.included_vcpus+" vCPU · "+c.included_memory_gib+" GiB RAM · "+c.included_storage_gib+" GiB SSD"));
      await card.locator("a").click();
      await page.locator("select[aria-label='GPU model'] option").nth(1).waitFor({state:"attached"});
      assert.equal(await page.getByLabel("GPU model",{exact:true}).inputValue(),name);
      assert.equal(await page.getByLabel("GPUs per host").inputValue(),String(count));
    }
  }
  await visit("/gpu-cloud");
  for (const el of await page.locator(".result-grid summary").all()) {await el.focus();await page.keyboard.press("Enter");}
  assert.equal(await page.locator(".result-grid details[open]").count(),3);
  await page.locator(".multi-examples b").filter({hasText:"$"}).nth(1).waitFor();
  await scan("expanded benchmarks");
  await screenshot("gpu-cloud-settings");
  for (const [path,interest] of [["/apps",""],["/apps/video","video"],["/apps/image","image"],["/apps/llm","inference"],
      ["/apps/training","training"],["/apps/development","development"],["/apps/audio",""],["/pricing",""],
      ["/gpus","development"],["/gpu-cloud","development"],["/showcase/light-over-the-ridge","video"]]){
    await visit(path);
    for(const width of [1440,1120,1024,820,768,390,366,360,320]){
      await page.setViewportSize({width,height:844});
      assert(await page.locator(".header-inner").evaluate(el=>el.scrollWidth<=el.clientWidth+1),path+" header "+width);
    }
    const cta=path.startsWith("/showcase/") ? page.locator(".project-view") : page.locator(".header-actions");
    await cta.getByRole("link",{name:"Request Early Access"}).click();
    assert.equal(new URL(page.url()).search,interest ? "?use="+interest : "");
    assert.equal(await page.locator("[name=purpose]").inputValue(),interest);
    assert.equal(await page.locator("form :is(input,textarea,select):visible").count(),3);
    results.interests.push([path,interest]);
  }
  await visit("/early-access?use=constructor");
  assert.equal(await page.locator("[name=purpose]").inputValue(),"");
  for(const [width,theme] of [[1440,"dark"],[768,"light"],[390,"dark"],[360,"light"]]){
    await page.setViewportSize({width,height:900});
    if((await page.locator("html").getAttribute("data-theme"))!==theme)await page.locator(".theme-toggle").click();
    await page.locator("[name=purpose]").selectOption("training");
    const toggle=page.locator(".early-details summary");
    await toggle.focus();await page.keyboard.press("Space");
    assert.equal(await page.locator(".early-details :is(input,textarea,select):visible").count(),5);
    assert.equal(await page.locator(".early-details :required").count(),0);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await scan("optional fields "+width);
    await screenshot("early-access-expanded-"+theme+"-"+width);
    await page.locator("[name=requirements]").fill("24 GiB");
    await toggle.click();
    await page.locator("[name=purpose]").selectOption("video");
    assert.equal(await page.locator("form").evaluate(e=>new FormData(e).get("requirements")),"24 GiB");
    await page.locator("[name=requirements]").evaluate(el=>{el.value="";});
  }
  const projects=(await get("showcase")).projects;
  for(const p of projects) {
    await visit("/showcase/"+p.slug);
    const canonical="https://coresome.eu/showcase/"+p.slug;
    assert.equal(await page.locator('meta[property="og:url"]').getAttribute("content"),canonical);
    assert.equal(await page.locator('meta[property="og:image"]').getAttribute("content"),"https://coresome.eu/social/"+p.media+".jpg");
    assert.equal(await page.locator(".project-view .home-button").getAttribute("href"),p.product);
    assert.equal(new URL(await page.locator(".project-view a[target=_blank]").getAttribute("href")).searchParams.get("url"),canonical);
    await page.evaluate(()=>Object.defineProperty(navigator,"clipboard",{value:{writeText:async url=>window.copiedUrl=url}}));
    await page.getByRole("button",{name:"Copy link"}).click();
    assert.equal(await page.evaluate(()=>window.copiedUrl),canonical);
    results.shareLinks++;
  }
  assert.deepEqual(results.errors,[]);
  if(out) await writeFile(out+"/refinement.json",JSON.stringify(results,null,2)+"\n");
  console.log("PASS",results.packages.length,"packages",results.interests.length,"product paths",results.scans.length,"axe scans",results.shareLinks,"share pages");
}finally{ await browser.close(); }
