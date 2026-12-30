import assert from "node:assert/strict";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

const base=new URL(process.env.CORESOME_E2E_URL||"http://127.0.0.1:4173");
const output=process.env.DISCOVERY_EVIDENCE;
const local=base.hostname==="127.0.0.1";
const result={pages:[],checks:[],violations:[],errors:[]};
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const slug="light-over-the-ridge";
const shot=async(p,id)=>{ if(output) await p.screenshot({fullPage:true,path:output+"/"+id+".png"}); };
async function check(p,name) {
  const issues=await p.evaluate(async()=>{
    await document.fonts.ready;
    await Promise.all([...document.images].map(im=>{im.loading="eager";return im.decode();}));
    return [...document.querySelectorAll("html,main,main article,main button,main a,main h1,main h2,main h3,.header-inner")].filter(
      el=>el.scrollWidth>el.clientWidth+2&&getComputedStyle(el).display!=="inline").map(el=>el.tagName+"."+el.className);
  });
  assert.deepEqual(issues,[],name+" overflows "+issues.join(", "));
  if(process.env.AXE_SOURCE && /-(1440|390)$/.test(name)){
    await p.evaluate(await readFile(process.env.AXE_SOURCE,"utf8"));
    const scan=await p.evaluate(async()=>{const r=await window.axe.run();return r.violations.map(v=>[v.id,v.nodes.slice(0,3).map(n=>n.target[0])]);});
    if(scan.length) result.violations.push([name,...scan]);
  }
  result.pages.push(name);
  if(/-(1440|390)$/.test(name)||process.env.ALL_SHOTS)await shot(p,name);
}
try{
  if(output)await mkdir(output,{recursive:true});
  const p=await browser.newPage({reducedMotion:"reduce", viewport:{width:1440,height:960}});
  p.setDefaultTimeout(9000);
  p.on("pageerror",err=>result.errors.push(err.name));
  const requests=[];
  p.on("request",r=>requests.push(new URL(r.url()).pathname));
  for (const [id,path] of [["gallery","/showcase"],["film","/showcase/"+slug],["early-access","/early-access"],["compute","/gpu-cloud"],["about","/about"]]){
    const response=await p.goto(new URL(path,base).href,{waitUntil:"networkidle"});
    assert.equal(response.status(),200);
    await p.locator("main h1").waitFor();
    assert.equal(await p.locator('link[rel="canonical"]').getAttribute("href"),"https://coresome.eu"+path);
    assert.ok((await p.locator('meta[property="og:image"]').getAttribute("content")).startsWith("https://coresome.eu/social/"));
    for (const theme of ["dark","light"]){
      if((await p.locator("html").getAttribute("data-theme"))!==theme)await p.locator(".theme-toggle").click();
      for(const width of [1920,1440,1280,1024,768,430,390,360]){
        await p.setViewportSize({width,height:width>900?960:844});
        await check(p,id+"-"+theme+"-"+width);
      }
    }
    if(id==="gallery"){
      await p.getByRole("group",{name:"Filter projects"}).waitFor();
      for(const category of ["Image","Audio","Video"]){
        await p.getByRole("button",{name:category,exact:true}).click();
        const labels=await p.locator(".gallery-grid small").allTextContents();
        assert.ok(labels.length && labels.every(label=>label.startsWith(category)));
      }
      await p.locator(".reel-control").click();
      await p.waitForFunction(()=>document.querySelector("dialog video")?.currentTime>.08);
      await p.keyboard.press("Escape");
      result.checks.push("category filters and edited showreel");
    }
    if(id==="film"){
      assert.match(await p.locator("main").innerText(),/0\.9934/);
      assert.ok((await p.locator('[href^="https://www.linkedin.com"]').getAttribute("href")).includes(encodeURIComponent("https://coresome.eu"+path)));
      await p.locator(".project-view video").evaluate(v=>v.play());
      await p.waitForFunction(()=>document.querySelector("video")?.currentTime>.1);
      result.checks.push("project provenance, sharing and playback");
    }
    if(id==="early-access"){
      await p.locator("form button.home-button").click();
      assert.equal(await p.locator("input[name=name]").evaluate(el=>el.matches(":invalid")),true);
      assert.deepEqual(await p.locator("form :required").evaluateAll(fields=>fields.map(f=>f.name)),["name","email"]);
      assert.equal(await p.locator("form textarea[name=project]:optional").count(),1);
      assert.equal(await p.locator("form select").count(),0);
      result.checks.push("only name and email required, optional project");
    }
    if(id==="compute"){
      for (const button of await p.locator(".demo-controls button").all()){
        await button.focus(); await p.keyboard.press("Enter");
        assert.equal(await button.getAttribute("aria-pressed"),"true");
      }
      result.checks.push("keyboard developer examples");
    }
  }
  assert.ok(!requests.some(r=>r.endsWith("/interaction")));
  for (const name of ["early-access/search","showcase"]){
    const res=await p.request.post(new URL("/api/v1/admin/"+name,base).href,{data:{},headers:{Origin:base.origin}});
    assert.equal(res.status(),401);
  }
  result.checks.push("unauthenticated owner actions denied, optional measurement off");
  const home=await browser.newPage({viewport:{width:1440,height:960}});
  await home.goto(base.href,{waitUntil:"domcontentloaded"});
  await home.getByRole("group",{name:"Creator Studio workflow"}).waitFor({state:"attached"});
  await home.waitForFunction(()=>document.querySelector(".hero-motion video")?.currentTime>.2);
  assert.ok(await home.locator(".hero-motion video").evaluate(v=>v.muted&&!v.loop&&v.duration<8));
  await home.locator(".motion-toggle").click();
  assert.ok(await home.locator(".hero-motion video").evaluate(v=>v.paused));
  await home.locator(".motion-toggle").click();
  await home.waitForFunction(()=>document.querySelector(".hero-motion video")?.ended);
  assert.equal(await home.locator(".hero-motion .visible").count(),0);
  result.checks.push("muted single pass, pause/resume and poster return");
  for(const kind of ["mobile","save-data","reduced","offline"]){
    const page=await browser.newPage({viewport:{width:kind==="mobile"?390:1440,height:900},reducedMotion:kind==="reduced"?"reduce":"no-preference"});
    const video=[];
    if(kind==="save-data") await page.addInitScript(()=>Object.defineProperty(navigator,"connection",{value:{saveData:true}}));
    if(kind==="offline") await page.route(/\/home\/hero\.(mp4|webm)/,r=>r.abort());
    page.on("request",r=>{if(/\.(mp4|webm)$/.test(r.url())) video.push(r.url());});
    await page.goto(base.href,{waitUntil:"networkidle"});await page.waitForTimeout(2700);
    if(kind!=="offline")assert.deepEqual(video,[]);
    assert.ok(await page.locator("img.hero-still").evaluate(im=>im.naturalWidth>0));
    result.checks.push(kind+" poster");
    await page.close();
  }
  const projects=(await (await p.request.get(new URL("/api/v1/public/showcase",base).href)).json()).projects;
  const sitemap=await (await p.request.get(new URL("/sitemap.xml",base).href)).text();
  for(const project of projects){
    const path="/showcase/"+project.slug;
    const doc=await (await p.request.get(new URL(path,base).href)).text();
    assert.ok(doc.includes("https://coresome.eu"+path)&&doc.includes("/social/"+project.media+".jpg"));
    assert.ok(sitemap.includes(path+"<"));
    for(const asset of [project.poster,project.src,"/social/"+project.media+".jpg"].filter(Boolean)){
      const res=await p.request.head(new URL(asset,base).href);
      assert.equal(res.status(),200);
      assert.match(res.headers()["content-type"],/^(image|video|audio)\//);
    }
  }
  result.checks.push(projects.length+" published projects, metadata, assets and sitemap");
  assert.deepEqual(result.errors,[]);assert.deepEqual(result.violations,[]);
}finally{
  await browser.close();
  if(output)await writeFile(output+"/tests.json",JSON.stringify(result,null,2)+"\n");
  console.log(result.pages.length,"layouts",result.checks.length,"checks",JSON.stringify(result.violations));
}
