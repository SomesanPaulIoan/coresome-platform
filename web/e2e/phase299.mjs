import {chromium, firefox, webkit, expect} from "@playwright/test";
import {join} from "node:path";
import {writeFileSync} from "node:fs";
import assert from "node:assert/strict";

const [port,dir,engine,w,id]=process.argv.slice(2);
const width=Number(w), height=width<800?844:960, mobile=width<800;
const root="http://127.0.0.1:"+port+"/app/";
const browser=engine==="chrome"?await chromium.launch({channel:"chrome",args:["--disable-gpu"]}):
  await ({firefox,webkit})[engine].launch({executablePath:process.env.STUDIO_BROWSER_PATH});
const context=await browser.newContext({viewport:{width,height},recordVideo:{dir,size:{width,height}}});
const page=await context.newPage(), errors=[];
page.on("pageerror",e=>errors.push(e.message));
page.setDefaultTimeout(15000);
const room=page.locator(".cut"), button=(name,area=room)=>area.getByRole("button",{name,exact:true}).first();
const tool=async name=>mobile?page.getByLabel("Editing tool").selectOption({label:name}):
  button(name,page.locator(".cut-nav")).click();
const snap=async name=>{
  await page.waitForTimeout(300);
  await page.screenshot({path:join(dir,name+".png"),fullPage:true,animations:"disabled"});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth)<=width);
};
const speed=room.getByLabel("Speed",{exact:true});
const editor=async()=>{
  if(await button("Timeline").getAttribute("aria-pressed")!=="true")await button("Timeline").click();
  if(mobile&&!await speed.isVisible())await button("Inspector").click();
};
const seek=async n=>{
  await page.getByLabel("Playhead",{exact:true}).evaluate((e,k)=>{e.value=k;e.dispatchEvent(new Event("input"));},n);
  await expect(page.locator(".cut-buffer")).toBeHidden({timeout:15000});
};
const frame=()=>page.locator(".cut-picture").evaluate(c=>{
  const ctx=c.getContext("2d");
  let value=0;
  for(let bit=0;bit<8;bit++){
    if(ctx.getImageData((36+34*bit)*c.width/320,148*c.height/180,1,1).data[0]>128)value+=1<<bit;
  }
  return value;
});
const checkTime=async n=>expect(room.getByLabel("Playhead",{exact:true})).toHaveAttribute("max",String(n));
const add=async title=>{
  await tool("Assets");
  await button("Add to timeline",room.locator(".cut-asset").filter({hasText:title})).click();
  await editor();
};
const state=async()=> (await (await page.request.get(root+"proxy/api/creator/projects/"+id)).json()).timeline;
const receipt={browser:browser.version(),engine,width};
try {
  await page.addInitScript(({id,mobile})=>{
    sessionStorage.setItem("creator:/app:project",id);
    localStorage.setItem("coresome-theme-preference",mobile?"light":"dark");
    const make=document.createElement.bind(document);
    window.testPlayers=[];
    window.seeks={};
    document.createElement=function(...args){
      const e=make(...args);
      if(["video","audio"].includes(args[0])){
        window.testPlayers.push(e);
        e.addEventListener("seeking",()=>{window.seeks[e.tagName]=(window.seeks[e.tagName]||0)+1;});
      }
      return e;
    };
  },{id,mobile});
  await page.goto(root);
  await room.waitFor();
  await add(/clock/i);
  const trim=room.getByLabel("Trim start · source frames",{exact:true});
  await trim.fill("24");await trim.press("Tab");
  await checkTime(216);
  await speed.selectOption("0.5");
  await checkTime(432);
  const cells=()=>room.locator('[data-track="video"] .cut-film[data-frames]').evaluateAll(list=>
    list.map(canvas=>canvas.dataset.frames.split(",").map(Number)));
  await expect.poll(async()=> (await cells()).length).toBe(1);
  const [trimmed]=await cells();
  assert(trimmed.length>=3&&trimmed.every(f=>f>=24&&f<240));
  await tool("Edit with AI");
  await room.getByLabel("From (seconds)").fill("2");
  await room.getByLabel("To (seconds)").fill("3.5");
  await button("Compare source and take").click();
  const dlg=page.getByRole("dialog",{name:"Compare versions"});
  const slider=dlg.getByLabel("Output frame");
  const pair=dlg.locator("video");
  const read=()=>pair.evaluateAll(v=>v.map(p=>p.seeking||p.readyState<2?-1:Math.round(p.currentTime*24)));
  await expect(slider).toHaveAttribute("max","35");
  await expect.poll(read).toEqual([48,0]);
  await button("Next frame",dlg).click();await expect.poll(read).toEqual([48,1]);
  await button("Next frame",dlg).click();await expect.poll(read).toEqual([49,2]);
  await slider.press("End");await expect.poll(read).toEqual([65,35]);
  await button("Loop",dlg).click();
  await expect(button("Loop",dlg)).toHaveAttribute("aria-pressed","true");
  await button("Play",dlg).click();
  await expect.poll(()=>slider.evaluate(e=>+e.value),{intervals:[30,50,100]}).toBeGreaterThan(20);
  await expect.poll(()=>slider.evaluate(e=>+e.value),{intervals:[30,50,100]}).toBeLessThan(12);
  await button("Pause",dlg).click();
  await button("Loop",dlg).click();
  await dlg.getByLabel("Review speed").selectOption("0.5");
  await button("Play",dlg).click();
  await expect.poll(()=>pair.evaluateAll(v=>v.map(p=>p.playbackRate))).toEqual([.25,.5]);
  await expect(button("Play",dlg)).toBeVisible({timeout:8000});
  await expect.poll(read).toEqual([65,35]);
  await snap("range");
  await dlg.getByLabel("View",{exact:true}).selectOption("split");
  await snap("split");
  await button("Close",dlg).click();
  await expect(pair).toHaveCount(0);
  await expect(room.getByLabel("From (seconds)")).toHaveValue("2");
  await expect(room.getByLabel("To (seconds)")).toHaveValue("3.5");
  await button("Replace range").click();
  const pieces=async()=>(await state()).clips.filter(c=>c.track==="video").sort((a,b)=>a.at-b.at);
  await expect.poll(async()=> (await pieces()).map(c=>[c.at,c.duration,c.speed,c.offset||0]))
      .toEqual([[0,48,.5,24],[48,36,1,0],[84,348,.5,66]]);
  await button("Undo").click();
  await expect.poll(async()=>(await pieces()).length).toBe(1);
  await button("Redo").click();
  await expect.poll(async()=>(await pieces()).length).toBe(3);
  await page.reload();
  await room.waitFor();
  await editor();
  await checkTime(432);
  receipt.reopened=[];
  for(const [tick,id] of [[0,24],[47,47],[84,66],[431,239]]){
    await seek(tick);
    await expect.poll(frame).toBe(id);
    receipt.reopened.push([tick,id]);
  }
  await seek(64);await snap("retake");
  await expect.poll(async()=> (await cells()).length).toBe(3);
  receipt.thumbnails=await cells();
  for (const [i,[start,stop]] of [[24,48],[0,36],[66,240]].entries()){
    const row=receipt.thumbnails[i];
    assert(row.length&&row.every((frame,n)=>frame>=start&&frame<stop&&(!n||row[n-1]<=frame)));
  }
  const extend=button("Continue this shot",room.locator(".cut-monitor"));
  await expect(extend).toHaveAttribute("title",/stride/i);
  const monitor=room.locator(".cut-shots"), head=room.getByLabel("Playhead",{exact:true});
  const inspect=monitor.getByRole("button",{name:/^Inspect shot in preview/});
  const previous=button("Previous shot",monitor),following=button("Next shot",monitor);
  await expect(inspect).toHaveAttribute("title",/stride/i);
  await inspect.click();
  await expect(head).toHaveValue("64");
  await expect(inspect).toHaveAttribute("aria-pressed","true");
  await expect(room.locator(".cut-current")).toContainText(/stride/i);
  await following.click();
  await expect(head).toHaveValue("84");
  await expect(following).toBeDisabled();
  await expect.poll(frame).toBe(66);
  await previous.click();
  await expect(head).toHaveValue("48");
  await previous.click();
  await expect(head).toHaveValue("0");
  await expect(previous).toBeDisabled();
  await expect.poll(frame).toBe(24);
  await seek(64);
  await expect(inspect).toHaveAttribute("aria-pressed","false");
  await inspect.click();
  await snap("inspector");
  receipt.inspected=[64,84,48,0,64];
  await extend.click();
  const reference=room.locator('img[alt="Selected reference frame"]');
  await expect(reference).toHaveAttribute("src",/\/frame-35$/);
  await expect.poll(()=>reference.evaluate(p=>p.complete&&p.naturalWidth>0)).toBe(true);
  receipt.continuation=35;
  await seek(432);
  await expect(extend).toHaveAttribute("title",/clock/i);
  await seek(64);
  await button("Export MP4").click();
  await button("Queue MP4",page).click();
  await page.waitForTimeout(650);
  assert.deepEqual(errors,[]);
  Object.assign(receipt,{frames:[[48,0],[48,1],[49,2],[65,35]],loop:true,rate:[.25,.5],undo:true,redo:true});
  writeFileSync(join(dir,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
} catch(e) {
  console.error(errors,await page.evaluate(()=>[document.querySelector(".cut-detail")?.textContent,
    document.querySelector(".cut-buffer")?.textContent,document.querySelector('.cut input[type="range"]')?.value,window.seeks,window.testPlayers?.slice(-5).map(x=>[x.tagName,x.currentTime,x.paused,x.seeking,x.readyState,x.error?.message])]));
  await page.screenshot({path:join(dir,"diagnostic.png"),fullPage:true});throw e;
} finally {
  await context.close();
  await page.video().saveAs(join(dir,"session.webm"));
  await browser.close();
}
