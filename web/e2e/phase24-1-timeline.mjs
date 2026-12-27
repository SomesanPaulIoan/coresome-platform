import { chromium, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import assert from "node:assert/strict";
const baseline = process.env.BASELINE;
const dir = "screenshots/phase24-1/"+(process.env.STAGE||(baseline?"before":"after"));
mkdirSync(dir,{recursive:true});
const root = baseline ? baseline + "/static" : "gateway/static";
const caps=JSON.parse(execFileSync("python3",["-c",`import json
from coresome.creator_capabilities import A14B, studio_controls
print(json.dumps(studio_controls(A14B,storyboard=True,voices=[])))`]));
const base="/workspace/"+"1".repeat(32);
const results=[];
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try{
for(const width of (process.env.WIDTHS||"390 768 1280 1440").split(" ").map(Number)){
for (const theme of ["light","dark"]){
 const count = theme==="light"?10:30;
 const page=await browser.newPage({viewport:{width,height:width<600?844:960},hasTouch:width<1000,reducedMotion:theme==="light"?"reduce":"no-preference"});
 const errors=[];page.on("pageerror",e=>errors.push(e.message));
 let project={id:"test-film",version:1,title:"First light",instruction:"Follow the coast at sunrise",canvas:{aspect:"16:9"},target_duration:30,
 scenes:Array.from({length:count},(_,i)=>({id:"test-"+i,title:["Headland","Foam","Tidal pool","Wet sand","Palm shadows","Dunes","Inlet","Ripple","Reflection","Horizon"][i%10],visual_prompt:"Early light on a quiet coastline.",length:49,fit:"crop",reference_strategy:"none",job:null}))};
 let saves=0,reads=0;
 await page.route("**/*",route=>{
  const u=new URL(route.request().url()),p=u.pathname.slice(base.length+1),send=json=>route.fulfill({json});
  if(u.origin!=="http://localhost")return route.abort();
  if(p.endsWith("/meta"))return send({kind:"comfyui",name:"Creator Studio",profile:"video",creator_studio:caps,selected_model_id:"wan22-t2v-a14b-fp8",upstream_healthy:true,workflows:["text_to_video"],models:[{id:"wan22-t2v-a14b-fp8",name:"Wan 2.2 T2V-A14B",state:"ready",workflows:["text_to_video"]}]});
  if(p.endsWith("/queue"))return send({jobs:[],projects:[{id:project.id,title:project.title}]});
  if(p.endsWith("/projects/save")){saves++;project={...route.request().postDataJSON(),version:project.version+1};return send(project)}
  if(p.endsWith("/projects/test-film")){reads++;return send(project)}
  if(!p||/^[a-z-]+\.js$|^brand\/[a-z.-]+\.svg$/.test(p))return route.fulfill({path:root+"/"+(p||"application.html")});
  return send({workspaces:[],files:[],entries:[]});
 });
 await page.addInitScript(({theme,base})=>{localStorage.setItem("coresome-theme-preference",theme);sessionStorage.setItem("creator:"+base+":project","test-film")},{theme,base});
 const cards=page.locator("#creator-timeline .creator-shot"), rail=page.locator("#creator-timeline");
 const scroll=()=>rail.evaluate(t=>t.scrollLeft);
 const selected=()=>page.locator('.creator-shot[aria-pressed=true]').getAttribute("data-scene-id");
 const open=async()=>{await page.goto("http://localhost"+base+"/");await page.locator("#creator-studio-mode").click();await expect(cards).toHaveCount(count)};
 await open();
 await rail.evaluate(t=>{t.scrollIntoView({block:"center"});t.scrollLeft=t.scrollWidth});
 await page.waitForTimeout(250);
 const prior=await scroll(), top=await page.evaluate(()=>scrollY);
 const card=cards.nth(count-2);const start=performance.now();
 if(width<1000)await card.tap();else await card.click();
 await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
 const elapsed=performance.now()-start;
 const after=await scroll();
 results.push({width,theme,count,prior,after,interaction_ms:Math.round(elapsed),vertical_delta:await page.evaluate(()=>scrollY)-top});
 await page.screenshot({path:dir+"/timeline-"+width+"-"+theme+".jpg",quality:86});
 console.log(results.at(-1));
 if(!baseline){
  assert(prior>0&&Math.abs(after-prior)<=1);
  assert(Math.abs(results.at(-1).vertical_delta)<=1);
  await expect(card).toBeFocused();
  await page.keyboard.press("ArrowRight");await expect(cards.last()).toBeFocused();
  await page.keyboard.press("Home");await expect(cards.first()).toBeFocused();
  await page.keyboard.press("End");await expect(cards.last()).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  const marker=await selected(); const position=await scroll();
  const prevReads=reads;
  project.scenes[count-2].stale=true;
  await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
  await expect.poll(()=>reads).toBeGreaterThan(prevReads);
  await expect(card).toContainText(/changed|outdated/i);
  assert.equal(await scroll(),position);await expect(card).toBeFocused();
  await page.locator("#creator-scene-title").fill("Quiet water");
  await expect.poll(()=>saves).toBeGreaterThan(0);
  assert.equal(await scroll(),position);
  await open();assert.equal(await selected(),marker);await expect(card).toContainText("Quiet water");
  assert(Math.abs(await scroll()-position)<=1);
  await page.locator("#creator-move-left").click();assert.equal(await selected(),marker);
  await page.locator("#creator-remove-scene").click();await expect(cards).toHaveCount(count-1);
  await page.locator("#creator-duplicate-scene").click();await expect(cards).toHaveCount(count);
  await page.locator("#creator-remove-scene").click();await page.locator("#creator-add-scene").click();
  await expect(cards).toHaveCount(count);await expect(cards.last()).toHaveAttribute("aria-pressed","true");
 }
 assert.deepEqual(errors,[]);await page.close();
}}
}finally{await browser.close();writeFileSync(dir+"/timeline.json",JSON.stringify(results,null,2)+"\n")}
