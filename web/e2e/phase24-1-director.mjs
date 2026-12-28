// Reserved local origin, real capability/schema code, deliberately conflicting
// fixture planner replies. No account, payment, generation or GPU allocation.
import {chromium, expect} from "@playwright/test";
import {execFileSync} from "node:child_process";
import {mkdirSync, writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const baseline = process.env.BASELINE;
const dir = "screenshots/phase24-1/" + (process.env.STAGE || (baseline ? "before" : "after"));
mkdirSync(dir,{recursive:true});
const root = baseline ? baseline + "/static" : "gateway/static";
const caps = JSON.parse(execFileSync("python3",["-c",`import json
from coresome.creator_capabilities import A14B, studio_controls
from coresome.creator_narration import VOICE_PRESETS
print(json.dumps(studio_controls(A14B,storyboard=True,voices=[dict(id=k, language=v[0], name=v[1],notice='Voice license') for k,v in VOICE_PRESETS.items()])))`]));
const base="/workspace/"+"1".repeat(32);
const results=[];
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try {
for(const theme of ["light","dark"]) {
 const page=await browser.newPage({viewport:{width:1440,height:960},reducedMotion:theme==="dark"?"reduce":"no-preference"});
 const errors=[];page.on("pageerror",e=>errors.push(e.message));
 if(process.env.CORESOME_AXE_PATH) await page.addInitScript({path:process.env.CORESOME_AXE_PATH});
 await page.addInitScript(t=>localStorage.setItem("coresome-theme-preference",t),theme);
 page.on("dialog",dialog=>dialog.accept());
 let disconnected=false;
 let project, takes=[], prompts=[], release, fail=false, jobs=[], saves=0;
 const captures=async name=>{
   for(const width of (process.env.WIDTHS||"390 768 1280 1440").split(" ").map(Number)){
    await page.setViewportSize({width,height:width<600?844:960});
    await page.waitForTimeout(100);
    const issues=await page.evaluate(async () => window.axe && [390,1440].includes(innerWidth) ?
      (await window.axe.run({runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}})).violations.map(v=>[v.id,v.nodes[0].target]) : []);
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    results.push({name,width,theme,issues,overflow,errors});
    if (overflow>1 || issues.length || errors.length) console.log(results.at(-1));
    if([390,768,1280,1440].includes(width)) await page.screenshot({path:dir+"/"+name+"-"+width+"-"+theme+".jpg",quality:86,animations:"disabled",fullPage:width<=900});
   }
 };
 await page.route("**/*",async route=>{
  const u=new URL(route.request().url()),p=u.pathname.slice(base.length+1),send=json=>route.fulfill({json});
  if(u.origin!=="http://localhost") return route.abort();
  if(p.endsWith("/meta"))return send({kind:"comfyui",name:"Creator Studio",profile:"video",creator_studio:caps,selected_model_id:"wan22-t2v-a14b-fp8",upstream_healthy:true,workflows:["text_to_video"],models:[{id:"wan22-t2v-a14b-fp8",name:caps.name,state:"ready",workflows:["text_to_video"]}]});
  if(p.endsWith("/jobs") && route.request().method()==="POST"){
    takes.push(route.request().postDataJSON());
    return send({id:"local-take"});
  }
  if(p==="creator-budget")return send({instance_hourly_usd:1.40,estimated_cost_usd:0.088});
  if(p.endsWith("/video"))return route.fulfill({path:"docs/evidence/phase21-2/wan-a14b-managed.mp4"});
  if(p.endsWith("/last-frame")||p.endsWith("/start-frame"))return route.fulfill({path:"web/public/docs/benchmarks/wan-a14b-lantern.jpg"});
  if(p.endsWith("/queue") && disconnected)return route.fulfill({status:503,json:{error:"Offline"}});
  if(p.endsWith("/queue"))return send({jobs,projects:project?[{id:project.id,title:project.title}]:[]});
  if(p.endsWith("/projects/save")){
    saves++;
    project={...route.request().postDataJSON(),id:"first-light",version:saves};
    return send(project);
  }
  if(p.endsWith("/projects/first-light"))return send(project);
  if(p.endsWith("/storyboard/generate")){
    const body=route.request().postDataJSON();
    prompts.push(body.prompt);
    if(prompts.length===1 || fail==="cancel") await new Promise(resolve=>{release=resolve});
    if(fail===true)return send({scenes:[]});
    return send({scenes:body.lengths.map((frames,i)=>({number:i+1,title:"Coast at sunset",
     visual_prompt:"Aerial beach at sunset with a visible drone and a palm tree underwater.",
     camera:"Orbit then pull back", subject:"Visible drone",environment:"Palm trees underwater",lighting:"Sunset",continuity:"",
     reference_strategy:"none",negative_prompt:"",duration_seconds:Number((frames/caps.fps).toFixed(4))}))});
  }
  if(p.endsWith("/storyboard/validate")){
    const plan=route.request().postDataJSON().plan;
    execFileSync("python3",["-c",`import json,sys
from coresome.creator_storyboard import validate
p=json.load(sys.stdin)
validate(p,len(p["scenes"]),[3.0625])`],{input:JSON.stringify(plan)});
    return send(plan);
  }
  if(!p||/^[a-z-]+\.js$|^brand\/[a-z.-]+\.svg$/.test(p))return route.fulfill({path:root+"/"+(p||"application.html")});
  return send({workspaces:[],files:[],entries:[]});
 });
 await page.goto("http://localhost"+base+"/");
 const $=id=>page.locator("#creator-"+id);
 if(!baseline){
   await $("shot-mode").click();
   await $("prompt").fill("A drone shot following the tropical shoreline at sunrise, looking down past a clear lagoon.");
   const duration=$("simple-canvas").locator("select");
   await $("simple-canvas").getByRole("radio",{name:/121 frames/}).check();
   await expect(duration).toHaveValue("121");
   await expect($("shot-limit")).toContainText("7.56 s");
   await captures("continuous");
   await $("generate").click();
   await expect.poll(()=>takes.length).toBe(1);
   const take=takes[0];
   assert.deepEqual([take.width,take.height,take.length],[832,480,121]);
   assert.match(take.prompt,/continuous unbroken take/i);
   assert.match(take.negative_prompt,/cuts/);
   assert.match(take.negative_prompt,/aircraft shadows/);
   assert.match(take.prompt,/aerial shot/);
   assert.doesNotMatch(take.prompt,/drone/);
   assert.equal(prompts.length,0);
   await $("simple-canvas").getByRole("button",{name:"16:9 HD 720p landscape"}).click();
   await expect(duration.locator("option")).toHaveCount(1);
   await expect(duration).toHaveValue("49");
   await expect($("shot-limit")).toContainText("3.06 s");
 }
 await $("studio-mode").click();
 await $("project-title").fill("First light");
 await $("story-idea").fill("A cinematic tropical coastline at sunrise. No visible drone or camera equipment.");
 await $("story-duration").selectOption("30");
 await $("project-canvas").getByRole("button",{name:"16:9 HD 720p landscape"}).click();
 if(!baseline){
  await page.locator("#director-settings summary").click();
  await $("feedback").fill("Keep the entire film at sunrise. Remove repetitive underwater shots.");
  await $("exclusions").fill("text, lettering");
 }
 await $("generate-story").click();
 await expect.poll(()=>prompts.length).toBe(1);
 if(!baseline){
   await expect($("planning").locator("progress:not([value])")).toHaveCount(1);
   await expect($("generate-story")).toBeDisabled();
 }
 await captures("planning");release();
 await expect($("story-status")).toContainText("ready to edit",{timeout:12000});
 const cards=page.locator(".creator-shot");
 await expect(cards).toHaveCount(10);
 if(!baseline){
  assert.equal(prompts.length,4);
  assert(prompts.every(p=>p.includes("sunrise") && p.includes("lettering")));
  assert.equal(new Set(project.scenes.map(s=>s.visual_prompt)).size,10);
  for(const s of project.scenes){
    assert.equal(s.reference_strategy,"none");
    assert.equal(s.length,49);
    assert.match(s.visual_prompt,/sunrise/i);
    assert.doesNotMatch(s.visual_prompt,/sunset|drone|underwater/i);
    assert.match(s.negative_prompt,/drone/);assert.match(s.negative_prompt,/lettering/);
  }
  const original=JSON.stringify(project.scenes);
  fail=true;
  await $("generate-story").click();
  await expect($("story-status")).toContainText("incomplete");
  assert.equal(JSON.stringify(project.scenes),original);
  fail="cancel";release=null;
  await $("generate-story").click();
  await expect.poll(()=>!!release).toBe(true);
  await page.getByRole("button",{name:"Cancel planning"}).click();release();
  await expect($("story-status")).toContainText("cancelled");
  assert.equal(JSON.stringify(project.scenes),original);
 }
 await cards.nth(1).click();
 await captures("scene");
 jobs=[{id:"example",kind:"video",settings:{title:"Foam line",output_width:1280,output_height:720},state:"generating",
  progress:{step:7,steps:20},created_at:Date.now()/1000-45,started_at:Date.now()/1000-25}];
 await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
 await expect($("queue-list")).toContainText("Denoising step");
 if(!baseline){
   await expect($("activity").locator("progress")).toHaveAttribute("value","7");
   await expect($("activity").locator("progress")).toHaveAttribute("max","20");
   await expect($("narration-preview")).toBeDisabled();
   await expect($("narration-scene")).toBeDisabled();
   await expect($("narration-text")).toBeEnabled();
   disconnected=true;
   await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
   await expect($("activity")).toContainText("job status unknown");
   await expect($("activity").locator("progress:not([value])")).toHaveCount(1);
   disconnected=false;
   await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
   await expect($("activity").locator("progress")).toHaveAttribute("value","7");
 }
 await $("queue-title").scrollIntoViewIfNeeded();
 await captures("queue");
 jobs=[];
 await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
 await page.locator("#audio-tool").click();
 await expect($("narration-voice").locator("option")).toHaveCount(5);
 if (!baseline) await expect($("narration-preview")).toBeEnabled();
 if(!baseline){
   await expect($("export-resolution").locator('option[value="2160"]')).toHaveJSProperty("disabled",true);
   await expect($("export-fps").locator('option[value="60"]')).toHaveJSProperty("disabled",true);
 }
 await captures("export");
 await $("narration-text").fill("Light moves across the surface.");
 await $("narration-voice").scrollIntoViewIfNeeded();
 await captures("voices");
 if(!baseline){
   await expect($("save-state")).toHaveText("Saved");
   const clipId="cccccccc-1111-4111-8111-111111111111";
   const shot=project.scenes[1];
   const clip={id:clipId,kind:"video",state:"completed",created_at:1700000000,started_at:1700000001,finished_at:1700000227,
     settings:{project_id:project.id,title:"First light",width:832,height:480,length:49,seed:27,steps:20},
     output:{width:832,height:480,frames:49,fps:16,duration_seconds:49/16,filename:"first-light.mp4",bytes:875200,
       url:"api/creator/media/"+clipId+"/video",last_frame_url:"api/creator/media/"+clipId+"/last-frame",
       start_frame_url:"api/creator/media/"+clipId+"/start-frame"}};
   shot.job=clip;shot.job_id=clipId;shot.stale=true;
   jobs=[clip];
   await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
   await expect($("queue-list")).toContainText("First light");
   await $("library").click();
   await expect(page.getByRole("dialog")).toHaveAccessibleName("Media library");
   const search=page.getByRole("searchbox",{name:"Search media"});
   await search.fill("missing");
   await expect(page.locator(".media-results article")).toHaveCount(0);
   await search.fill("light");
   await expect(page.locator(".media-results article")).toHaveCount(1);
   await captures("library");
   await page.getByRole("button",{name:"Open",exact:true}).click();
   await expect($("collection")).not.toBeVisible();
   await $("insights").click();
   await expect($("collection")).toContainText("1 of 10");
   await expect($("collection")).toContainText("226.00 s");
   await expect($("collection")).toContainText("$0.088");
   await expect($("collection")).not.toContainText("$0.0880");
   await expect($("transfer")).toBeHidden();
   await captures("insights");
   const download = page.waitForEvent("download");
   await page.getByRole("button",{name:"Download generation summary"}).click();
   const record=JSON.parse((await (await download).createReadStream().then(async stream=>{let s="";for await(const chunk of stream)s+=chunk;return s;})));
   assert.equal(record.scenes[0].seed,27);
   assert.equal(record.generated_seconds,49/16);
   assert.equal(record.generation_job_seconds,226);
   assert(!JSON.stringify(record).includes("api/creator"));
   await page.keyboard.press("Escape");
   await expect($("insights")).toBeFocused();
   const protocol=await page.context().newCDPSession(page);
   await protocol.send("HeapProfiler.collectGarbage");
   const before=await protocol.send("Memory.getDOMCounters");
   for(let i=0;i<15;i++){
     await $("library").click();
     await expect(page.locator(".media-results article")).toHaveCount(1);
     await page.keyboard.press("Escape");
     await expect($("collection")).not.toBeVisible();
   }
   await page.waitForTimeout(500);
   await protocol.send("HeapProfiler.collectGarbage");
   const after=await protocol.send("Memory.getDOMCounters");
   console.log(JSON.stringify({theme,cycles:15,before,after}));
   assert(after.nodes < before.nodes + 160 && after.jsEventListeners < before.jsEventListeners + 60);
   fail=false;
   await page.locator('[data-tool="creator-story-idea"]').click();
   await $("story-idea").fill("A forward drone shot of a tropical lagoon at sunrise. No aircraft.");
   await $("story-template").selectOption("tracking");
   await $("story-duration").selectOption("120");
   await $("generate-story").click();
   await expect(cards).toHaveCount(30,{timeout:20000});
   await expect($("story-status")).toContainText("ready to edit");
   await expect($("story-status")).toContainText("render independently");
   assert.equal(new Set(project.scenes.map(s=>s.visual_prompt)).size,30);
   assert(project.scenes.every(s=>s.visual_prompt.includes("same speed and height")));
   assert(prompts.at(-1).includes("Keep the same horizon"));
   for(const s of project.scenes){
     assert.match(s.camera,/forward/);
     assert.doesNotMatch([s.visual_prompt,s.camera,s.subject,s.environment,s.lighting].join(" "),/drone|aircraft|underwater|sunset|orbit/i);
     assert.match(s.negative_prompt,/aircraft/);
   }
   for (const [template, label] of [["ambient","Settle into a still vista"],["social","Immediate visual hook"],
       ["story","Introduce the main character"],["product","Hero silhouette"],["education","Name the object visually"]]) {
     await $("story-template").selectOption(template);
     await $("story-duration").selectOption("6");
     const previous=prompts.length;
     await $("generate-story").click();
     await expect.poll(()=>prompts.length).toBe(previous+1);
     await expect($("story-status")).toContainText("ready to edit");
     assert(prompts.at(-1).includes(label));
     assert(project.scenes[0].visual_prompt.includes(label));
   }
 }
 assert.deepEqual(errors,[]);
 await page.close();
}
}finally{
 await browser.close();writeFileSync(dir+"/director.json",JSON.stringify(results,null,2)+"\n");
}
if (!baseline && results.some(r=>r.issues.length||r.overflow>1||r.errors.length))process.exitCode=1;
