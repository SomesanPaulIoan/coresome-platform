import { chromium, firefox, webkit } from "playwright";
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
const origin = "http://127.0.0.1:"+Number(process.argv[2])+"/app/";
const out=process.argv[3], campaign=process.argv[4]==="3", ada=process.argv[5]==="ada";
mkdirSync(out,{recursive:true});
const engine=process.env.STUDIO_BROWSER||"chrome";
const browser=engine==="chrome"?await chromium.launch({channel:"chrome",args:["--disable-gpu"]}):
  await ({firefox,webkit})[engine].launch({executablePath:process.env.STUDIO_BROWSER_PATH});
const context=await browser.newContext({viewport:{width:1440,height:1000},
  ...(campaign?{recordVideo:{dir:out,size:{width:1440,height:1000}}}:{})});
const page=await context.newPage();
await page.emulateMedia({reducedMotion:"reduce"});
const errors=[];
page.on("pageerror",e=>{errors.push(e.message);console.error(e.message,e.stack?.slice(0,400));});
page.on("response",r=>{if(r.status()>=400)console.error(r.status(),new URL(r.url()).pathname);});
const click = (name,root=page.locator(".cut")) => root.getByRole("button",{name,exact:true}).first().click({timeout:4000});
try{
  await page.goto(origin);
  await page.waitForSelector(".cut-nav",{timeout:5000});
  await page.getByLabel("Project name",{exact:true}).fill("Sunrise · Edit review");
  for(const [selector,arrow] of [["left","ArrowRight"],["right","ArrowLeft"],["bottom","ArrowUp"]]){
    const handle=page.locator(".grip-"+selector);
    await handle.focus();
    const before=Number(await handle.getAttribute("aria-valuenow"));
    assert(before>0);
    await handle.press(arrow);
    assert.equal(Number(await handle.getAttribute("aria-valuenow")),before+12);
    await handle.press("Enter");
    assert.equal(Number(await handle.getAttribute("aria-valuenow")),before);
  }
  const projectName=page.getByLabel("Project name",{exact:true});
  await projectName.focus();
  await projectName.press("End");
  await projectName.press("s");
  await projectName.press("Backspace");
  assert.equal(await projectName.inputValue(),"Sunrise · Edit review");
  await projectName.press("Tab");
  await page.waitForTimeout(100);
  assert(await page.evaluate(()=>document.activeElement.matches(":focus-visible") &&
    getComputedStyle(document.activeElement).outlineStyle!=="none"));
  await click("Media");
  const card=n=>page.locator(".cut-asset").filter({hasText:"Coast "+n+".mp4"});
  if (campaign) {
    await card(1).dragTo(page.locator('[data-track="video"]'),{targetPosition:{x:101,y:25}});
  }
  else await click("Add to timeline");
  await page.waitForSelector("[data-clip]",{timeout:4000});
  await page.locator("body").click({position:{x:6,y:6}});
  for(let n=0;n<12;n++)await page.keyboard.press("ArrowRight");
  await page.keyboard.press("s");
  assert.equal(await page.locator("[data-clip]").count(),2);
  await click("Undo");assert.equal(await page.locator("[data-clip]").count(),1);
  await click("Redo");assert.equal(await page.locator("[data-clip]").count(),2);
  const set=async(name,value)=>{
      const input=page.locator(".cut-inspector").getByLabel(name);
      await input.fill(String(value));await input.blur();
  };
  if(campaign) {
    await click("Add to timeline",card(2));
    await click("Add to timeline",card(3));
    await set("Cross dissolve",10);
    await page.locator('[data-track="video"] [data-clip]').first().click();
    let waveformReads=0;
    await page.route("**/api/creator/waveform?*",route=>{
      assert.equal(route.request().method(),"GET");
      return ++waveformReads===1 ? route.abort("connectionreset") : route.continue();
    });
    await click("Add audio");
    await page.waitForSelector(".cut-wave",{timeout:5000});
    assert.equal(waveformReads,2);
    assert.equal(await page.locator('[data-track="music"] [data-clip]').count(),1);
    await set("Length (frames)",ada?187:212);
    await set("Trim start",240);
    await set("Clip gain",.75);
    await set("Fade in",12);
    await set("Fade out",24);
    await page.locator('[data-track="video"] [data-clip]').nth(2).click();
  }
  await click("+ Title");
  await page.locator(".cut-inspector textarea").fill("FIRST LIGHT");
  await page.locator(".cut-inspector textarea").blur();
  if(ada) {
    await set("Start frame",135);
    await set("Y · %",46);
    await set("Fade in",8);
    await set("Fade out",8);
    await click("Add logo");
    await set("Length (frames)",48);
    await set("Start frame",135);
    await set("X · %",50);
    await set("Y · %",62);
    await set("Fade in",8);
    await set("Fade out",8);
    await page.locator('[data-track="title"] [data-clip]').click();
  }
  await click("Generate");
  await page.waitForTimeout(1700);
  if(campaign) {
    await click("Play");await page.waitForTimeout(1300);await click("Pause");
    await page.locator('[data-track="title"] [data-clip]').click();
  }
  for(const [width,height,theme] of [[1440,1000,"dark"],[1280,800,"light"],[820,1040,"light"],[390,844,"dark"]]){
    await page.setViewportSize({width,height});
    await page.evaluate(t=>document.documentElement.dataset.theme=t,theme);
    await page.waitForTimeout(260);
    await page.screenshot({path:out+"/editor-"+width+".png",fullPage:true});
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    const audit=await page.locator(".cut").first().evaluate(root=>{
      const visible=[...root.querySelectorAll("button,input:not([type=hidden]),textarea,select")].filter(
        e=>!!e.getClientRects().length);
      return {visible:visible.length,
        reduced:matchMedia("(prefers-reduced-motion: reduce)").matches,
        animations:visible.filter(e=>getComputedStyle(e).animationName!=="none").length};
    });
    // Use computed ARIA names. Nodes inside closed details can have layout
    // rectangles even though their label is excluded from innerText.
    const roles=["button","textbox","slider","combobox","spinbutton","checkbox"];
    audit.unnamed=[];
    for(const role of roles){
      const empty=page.locator(".cut").getByRole(role,{name:"",exact:true});
      if(await empty.count())audit.unnamed.push(role);
    }
    console.log(JSON.stringify({browser:browser.version(),engine,width,height,theme,...audit}));
    assert(audit.visible>5&&audit.reduced&&audit.animations===0);
    assert.deepEqual(audit.unnamed,[]);
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.reload();await page.waitForSelector("[data-clip]",{timeout:5000});
  assert.equal(await page.locator("[data-clip]").count(),ada?7:campaign?6:3);
  await click("Export MP4");
  if(campaign)await page.locator(".cut-export").getByRole("combobox",{name:"Resolution",exact:true}).selectOption("1080");
  const response=page.waitForResponse(r=>r.url().endsWith("/projects/export-timeline"),{timeout:6000});
  await click("Queue MP4",page.locator(".cut-export"));
  const job=await (await response).json();assert(job.id,JSON.stringify(job));
  let output;
  for(let retry=0;retry<300;retry++) {
    const saved=await (await page.request.get(origin+"proxy/api/creator/jobs/"+job.id)).json();
    if(saved.state==="failed")throw Error(saved.error);
    if(saved.output){output=saved.output;break;}
    await page.waitForTimeout(300);
  }
  assert(output?.frames);
  console.log(JSON.stringify({frames:output.frames,fps:output.fps,width:output.width,height:output.height,errors}));
  if(campaign&&!ada) {
    await click("Projects");
    await page.getByLabel("Search projects").fill("Sunrise");
    await page.locator(".cut-left").getByRole("button",{name:"Sunrise · Edit review"}).waitFor();
    await click("Media");
    const start=Date.now(), times=[];
    for(let i=1;i<=57;i++) {
      await click("Add to timeline",card(3));
      if([2,7,57].includes(i))times.push({elapsed_ms:Date.now()-start,clock:await page.locator(".cut-time").innerText()});
    }
    await page.waitForTimeout(1700);
    const scroll=page.locator(".cut-scroll");
    const left=await scroll.evaluate(el=>el.scrollLeft);
    assert(left>6000);
    await page.locator('[data-track="video"] [aria-pressed=true][data-clip]').click();
    await page.waitForTimeout(150);
    assert(Math.abs(await scroll.evaluate(el=>el.scrollLeft)-left)<2);
    const loaded=await page.locator("[data-clip]").count();
    assert(loaded<30);
    await page.screenshot({path:out+"/long-edit.png",fullPage:true});
    console.log(JSON.stringify({times,left,visible_clips:loaded,scroll_retained:true}));
  }
  if(campaign) {
    // Reopen in an independent tab with no sessionStorage pointer.
    const fresh=await context.newPage();
    let prompts=0;
    fresh.on("dialog", async d=>{prompts++;await d.dismiss();});
    await fresh.goto(origin);
    await fresh.locator(".cut-nav").waitFor();
    await click("Projects",fresh.locator(".cut-nav"));
    await click("Sunrise · Edit review",fresh.locator(".cut-left"));
    await fresh.locator('[data-track="video"] [data-clip]').first().waitFor({timeout:8000});
    assert.equal(await fresh.getByLabel("Project name",{exact:true}).inputValue(),"Sunrise · Edit review");
    assert.equal(prompts,0);
    await fresh.getByLabel("Project name",{exact:true}).fill("Unsaved work");
    await click("Projects",fresh.locator(".cut-nav"));
    await click("New project",fresh.locator(".cut-left"));
    assert.equal(prompts,1);
    assert.equal(await fresh.getByLabel("Project name",{exact:true}).inputValue(),"Unsaved work");
    await fresh.close();
    console.log("New tabs reopen saved projects. Real unsaved edits still prompt.");
  }
  assert.deepEqual(errors,[]);
}finally{
  await page.screenshot({path:out+"/last.png",fullPage:true});
  const recording=page.video();
  await context.close();
  if(recording) {
    await recording.saveAs(out+"/local-editor-test.webm");
    await recording.delete();
  }
  await browser.close();
}
