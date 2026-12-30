// Attended real-browser acceptance. No login capture, token logging, direct media writes or automatic relaunch.
import {chromium,expect} from "@playwright/test";
import {customer,logout} from "./phase24-3-customer.mjs";
import {randomUUID,createHash} from "node:crypto";
import {mkdirSync,writeFileSync,readFileSync,statSync} from "node:fs";
import {join,resolve} from "node:path";
import {createInterface} from "node:readline";
import {setTimeout as wait} from "node:timers/promises";
import assert from "node:assert/strict";
const [, , directory,gpu,mode,reference]=process.argv;
const phase282=process.env.IMAGE_STUDIO_282;
const video=gpu==="4090"&&mode==="--attended-internal-qa"&&reference;
if(reference)assert(video&&reference.endsWith(".png"));
const out=resolve(directory), site="https://coresome.eu",label=(phase282?"image282-":"image281-")+randomUUID().slice(0,12);
const rate=video?.35:{"4080":.18,"4080 SUPER":.20,"5080":.27,"4090":.35}[gpu];
assert(rate&&["--review","--attended-internal-qa"].includes(mode));
const address=process.env.CORESOME_CHROME_HOST_RESOLVER;
assert(!address||/^\d{1,3}(\.\d{1,3}){3}$/.test(address));
mkdirSync(out,{mode:0o700});
assert.equal(statSync(out).mode & 0o077,0);
const args=["--disable-gpu"];
if(address)args.push("--host-resolver-rules=MAP coresome.eu "+address+", MAP jupyter.coresome.eu "+address);
const browser=await chromium.launch({channel:"chrome",args});
const auth=await browser.newContext();
const signIn=await auth.newPage();
signIn.setDefaultTimeout(45000);
let context, page, studio, prior, credit, submitted=false, id, stage="sign in", captureIndex=0;
const report={gpu,rate,launches:0,files:[],unexpected:[],operations:[],production:true};
const receipt=step=>{
  stage=step;
  console.log(new Date().toISOString(),step);
  writeFileSync(join(out,"receipt.json"),JSON.stringify(report,null,2));
};
const safe=name=>{assert(/^[a-zA-Z0-9._-]{1,90}$/.test(name)&&!name.startsWith("."));return join(out,name)};
const get=async route=>{
  for(let n=0;n<4;n++){
    try{
      const data=await page.evaluate(async path=>{
        const r=await fetch("/api/v1/"+path,{cache:"no-store",redirect:"error",signal:AbortSignal.timeout(65000)});
        return r.ok?await r.json():null;
      },route);
      if(data)return data;
    }catch{}
    await wait(2000);
  }
  throw new Error("Status unavailable");
};
async function mine(){
  if(phase282&&id){
    const row=await get("instances/"+encodeURIComponent(id));
    assert(row.id===id&&row.name===label&&!prior.includes(row.id));
    return row;
  }
  const rows=(await get("instances")).instances.filter(x=>x.name===label&&!prior.includes(x.id));
  assert(rows.length<=1);
  if(!rows.length)return;
  if(id)assert.equal(rows[0].id,id);
  id=rows[0].id;
  return rows[0];
}
async function status(wanted){
  const at=Date.now();
  if(phase282&&wanted==="READY"){
    // Use the dashboard's live lifecycle view. Do not fetch a second fleet
    // snapshot every four seconds while the dashboard is following events.
    await expect(page.locator(".workspace-action-primary").filter({hasText:/Image Studio|ComfyUI|Image Generation/i}).first()).toBeEnabled({timeout:340000});
    assert.equal((await mine()).status,"READY");
    return Math.round((Date.now()-at)/1000);
  }
  do{
    const row=await mine();
    if(row?.status===wanted)return Math.round((Date.now()-at)/1000);
    if(["FAILED","TERMINATED"].includes(row?.status))throw new Error("Workspace unavailable");
    await wait(4000);
  }while(Date.now()-at<340000);
  throw new Error("Lifecycle timeout");
}
const screen=()=>studio.locator(".screen");
const element=name=>screen().getByLabel(name,{exact:true});
const button=name=>screen().getByRole("button",{name,exact:true});
async function open(){
  const trigger=page.locator(".workspace-action-primary").filter({hasText:/Image Studio|ComfyUI|Image Generation/i}).first();
  await expect(trigger).toBeEnabled({timeout:60000});
  [studio]=await Promise.all([context.waitForEvent("page"),trigger.click()]);
  studio.setDefaultTimeout(13000);
  studio.on("pageerror",e=>report.unexpected.push(e.name));
  studio.on("response",r=>{if(r.status()>=400)report.unexpected.push([r.status(),new URL(r.url()).pathname.split("/").at(-1).replace(/[0-9a-f]{12,}/g,"id").slice(0,30)])});
  await expect(element("Project name")).toBeVisible({timeout:75000});
  assert.equal(new URL(studio.url()).origin,"https://jupyter.coresome.eu");
  await expect(element("Model")).toBeVisible();
  const options=await element("Model").locator("option").allTextContents();
  assert.equal(options.length,gpu.startsWith("4080")?2:4);
  assert(!options.some(v=>/unavailable/.test(v)));
  report.models=options;
  await studio.screenshot({path:safe("opened-"+captureIndex+".png")});
}
async function closeStudio(){
  if(!studio||studio.isClosed())return;
  await studio.close();
  await studio.video().saveAs(safe("workspace-"+captureIndex++ +".webm"));
}
async function capture(name,click){
  const [file]=await Promise.all([studio.waitForEvent("download",{timeout:120000}),click()]);
  await file.saveAs(safe(name));
  const raw=readFileSync(safe(name));
  assert(raw.length>150);
  if(name.endsWith(".png"))assert.equal(raw.subarray(1,4).toString(),"PNG");
  if(name.endsWith(".csproject"))assert.equal(raw.subarray(0,8).toString(),"CORESI01");
  const info={name,bytes:raw.length,sha256:createHash("sha256").update(raw).digest("hex")};
  if(name.endsWith(".png"))info.size=[raw.readUInt32BE(16),raw.readUInt32BE(20)];
  report.files.push(info);
  console.log("download",name,info.bytes,info.size||"");
}
async function stopStart(){
  const title=await element("Project name").inputValue();
  await button("Save").click();await expect(screen().locator(".save")).toHaveText("Saved");
  await closeStudio();
  receipt("stop");
  await page.getByRole("button",{name:"Stop",exact:true}).first().click();
  await page.getByRole("button",{name:"Stop and keep files",exact:true}).click();
  report.stop_seconds=await status("STOPPED");
  receipt("start");
  await page.getByRole("button",{name:"Start",exact:true}).first().click();
  report.start_seconds=await status("READY");
  await open();
  await expect(element("Project name")).toHaveValue(title);
  assert(await screen().locator(".thumb").count()>0);
  report.recovered=true;
}
async function act(command){
  const [op,name,value,...more]=typeof command==="string"?["click",command]:command;
  switch(op){
    case "click": await button(name).click();break;
    case "field": await element(name).fill(String(value));await element(name).press("Tab");break;
    case "pick": await element(name).selectOption(String(value));break;
    case "tick": await element(name).setChecked(!!value);break;
    case "slider": {
      const field=element(name);await field.focus();await field.press("Home");
      const min=Number(await field.getAttribute("min"));
      for(let i=0;i<Number(value)-min;i++)await field.press("ArrowRight");
      await field.press("Tab");break;
    }
    case "screen": await studio.screenshot({path:safe(name+".png")});break;
    case "wait": await wait(Math.min(60000,Number(name)));break;
    case "viewport": await studio.setViewportSize({width:name,height:value});break;
    case "reload": await studio.reload();await element("Project name").waitFor();break;
    case "jobs": await screen().getByRole("button",{name:/^Queue/}).click();break;
    case "job": await screen().locator(".job").nth(name).getByRole("button",{name:value,exact:true}).click();break;
    case "thumb": await screen().locator(".thumb").nth(name).click();break;
    case "details": await screen().locator("summary").filter({hasText:name}).click();break;
    case "submit": await screen().locator("button.primary.wide").filter({hasText:name}).first().click();break;
    case "download": await capture(name,()=>button(value).click());break;
    case "upload": await screen().locator('input[aria-label="Source images"]').setInputFiles(safe(name));break;
    case "import": await element("Import signed project").setInputFiles(safe(name));break;
    case "confirmImport": await screen().getByRole("button",{name:/^Import .* images$/}).click({timeout:90000});break;
    case "cycle": await stopStart();break;
    case "drag": {
      const r=await screen().locator(".plane").boundingBox();assert(r);
      const xy=(x,y)=>[r.x+r.width*x,r.y+r.height*y];
      await studio.mouse.move(...xy(name,value));await studio.mouse.down();
      await studio.mouse.move(...xy(...more),{steps:24});await studio.mouse.up();break;
    }
    case "color": await element(name).evaluate((el,color)=>{el.value=color;el.dispatchEvent(new Event("change",{bubbles:true}))},value);break;
    case "complete": {
      await screen().getByRole("button",{name:/^Queue/}).click();
      const latest=screen().locator(".job").first();
      await expect(latest.locator("strong")).toContainText(/complete|failed|cancelled/,{timeout:170000});
      await expect(latest.locator("strong")).toContainText("complete");
      if(name)await expect(latest.locator("strong")).toContainText(name);
      const info=await latest.locator("strong,p").allTextContents();
      report.results??=[];
      report.results.push({at:new Date().toISOString(),info});
      console.log("completed",info[0],info[1]);
      break;
    }
    case "image": {
      await screen().locator(".job").first().getByRole("button",{name:"Compare",exact:true}).click();
      await capture(name,()=>button("Download full PNG").click());
      if(value)await studio.screenshot({path:safe(value+".png")});
      await button("End preview").click();break;
    }
    case "saved":
      await button("Save").click();await expect(screen().locator(".save")).toHaveText("Saved",{timeout:35000});break;
    case "status": break;
    default: throw new Error("Unknown action");
  }
  report.operations.push({op,when:new Date().toISOString()});
}
async function attend(){
  const input=createInterface({input:process.stdin,terminal:false});
  const deadline=setTimeout(()=>input.close(),20*60000);
  try{
    for await(const line of input){
      if(line.trim()==="finish")break;
      try{
        const commands=JSON.parse(line);
        assert(Array.isArray(commands)&&commands.length<=40);
        for(const command of commands)await act(command);
        await wait(500);
        console.log("status",(await screen().locator(".notice").innerText()).slice(0,160),
          "assets",await screen().locator(".thumb").count());
        await studio.screenshot({path:safe("current.png")});receipt("reviewed");
      }catch(e){
        console.log("Action stopped",e.name,e.stack?.split("\n").filter(l=>l.includes("phase28-production.mjs:")).map(l=>l.slice(-10)));
        await studio.screenshot({path:safe("current.png")}).catch(()=>{});
      }
    }
  }finally{clearTimeout(deadline);input.close()}
}
async function videoAcceptance(){
  const {review}=await import("./phase271-quote.mjs");
  const source=readFileSync(reference);
  const existing=JSON.parse(readFileSync(join(resolve(reference,".."),"receipt.json")));
  const hash=createHash("sha256").update(source).digest("hex");
  assert(existing.production&&existing.final_state==="TERMINATED"&&existing.logout&&
    existing.files.some(f=>f.sha256===hash&&reference.endsWith("/"+f.name)&&
      ["caribbean-edit.png","Caribbean-native.png"].includes(f.name)));
  const side=source.readUInt32BE(16);
  assert(source.subarray(0,8).toString("hex")==="89504e470d0a1a0a"&&
    source.readUInt32BE(20)===side&&[1024,2048].includes(side));
  report.source_pixels=[side,side];
  report.reference_sha256=hash;
  receipt("video quote");
  const q=await review(page,"RTX 4090",1,.35);
  assert(q.reviewedModel==="comfyui-video-wan22-ti2v-5b"&&q.template_id==="comfyui-video");
  report.signed=true;
  report.package={vcpus:q.configuration.vcpus,ram:q.configuration.memory_mb,ssd:q.configuration.storage_gib,
    profile:q.model_configuration_id,price:q.totals.per_hour_usd};
  await page.locator("#deployment-name").fill(label);
  const start=page.getByRole("button",{name:"Deploy instance",exact:true});
  await expect(start).toBeEnabled();
  assert(q.signature_expires_at>Date.now()/1000+5);
  receipt("video confirm");
  const event=page.waitForResponse(r=>r.url()===site+"/api/v1/instances"&&r.request().method()==="POST",{timeout:125000});
  submitted=true;await start.click();
  const response=await event,body=response.request().postDataJSON();
  assert(body.name===label&&body.expected_quote_signature===q.quote_signature&&body.model_id===q.reviewedModel);
  report.decision=response.status();assert(response.ok());id=(await response.json()).id;
  assert(id&&!prior.includes(id));report.launches++;
  receipt("video provision");report.provision_seconds=await status("READY");
  const row=await mine();assert(row.template_id==="comfyui-video"&&row.gpu.count===1&&row.gpu.model.endsWith("RTX 4090"));
  receipt("open video");
  const action=page.locator(".workspace-action-primary").filter({hasText:/Creator Studio|Video Generation|ComfyUI/i}).first();
  await expect(action).toBeEnabled({timeout:60000});
  [studio]=await Promise.all([context.waitForEvent("page"),action.click()]);
  studio.setDefaultTimeout(45000);
  await studio.locator("#comfy-form:visible,.cut-nav:visible,#creator-simple:visible").first().waitFor({timeout:80000});
  assert.equal(new URL(studio.url()).origin,"https://jupyter.coresome.eu");
  await studio.screenshot({path:safe("video-open.png")});
  report.editor=await studio.locator(".cut-nav").isVisible()?"timeline":
    await studio.locator("#creator-simple").isVisible()?"simple":"guided";
  const prompt="A steady camera on a tranquil Caribbean beach. Small wavelets ripple onto the sand. The palm fronds sway lightly. A white sailboat drifts gently in the distance. Natural sunlight and realistic motion.";
  let link;
  if(report.editor==="simple"){
    receipt("upload Creator Studio first frame");
    const form=studio.locator("#creator-simple");
    const square=form.locator(".creator-aspects button").filter({hasText:"1:1"});
    if(await square.isVisible())await square.click();
    const [imported]=await Promise.all([
      studio.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/creator/references/import")),
      form.locator('#creator-simple-reference input[type="file"]').setInputFiles(reference)
    ]);
    assert(imported.ok());
    const ref=await imported.json();
    assert.equal(ref.width,side);assert.equal(ref.height,side);
    await expect(form.locator("figcaption")).toContainText(side+" × "+side);
    await form.locator("#creator-prompt").fill(prompt);
    await studio.screenshot({path:safe("video-reference.png")});
    receipt("generate Creator Studio clip");
    const started=Date.now();
    const [job]=await Promise.all([
      studio.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/creator/jobs")),
      form.locator("#creator-generate").click()
    ]);
    const submitted=job.request().postDataJSON();
    assert(job.ok()&&ref.id&&submitted.reference===ref.id);
    report.first_frame_verified=true;
    report.clip={width:submitted.width,height:submitted.height,frames:submitted.length,fit:submitted.fit,prompt};
    link=studio.locator("#creator-preview-actions").getByRole("link",{name:"Download MP4",exact:true});
    try{await link.waitFor({timeout:480000})}catch(e){await studio.screenshot({path:safe("video-decision.png")});throw e}
    report.video_seconds=(Date.now()-started)/1000;
    await studio.screenshot({path:safe("video-result.png")});
    const frame=studio.locator('#creator-preview-actions a[download="last-frame.png"]');
    if(await frame.isVisible())await capture("video-last-frame.png",()=>frame.click());
  }else if(report.editor==="timeline"){
    const room=studio.locator(".cut"),nav=room.locator(".cut-nav");
    const go=name=>nav.getByRole("button",{name,exact:true}).click();
    await go("Generate");
    await room.getByRole("combobox",{name:"Creation",exact:true}).selectOption("image");
    await room.getByRole("combobox",{name:"Generation model",exact:true}).selectOption("wan22-ti2v-5b");
    const left=room.locator(".cut-left");
    await left.locator('.cut-ref .creator-reference input[type="file"]').setInputFiles(reference);
    await expect(left.locator(".creator-reference figcaption")).toContainText(side+" × "+side);
    await left.getByLabel("Prompt",{exact:true}).fill(prompt);
    await studio.screenshot({path:safe("video-reference.png")});
    receipt("generate first-frame clip");
    const started=Date.now();
    const [post]=await Promise.all([
      studio.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname.endsWith("/creator/jobs")),
      left.getByRole("button",{name:"Animate image",exact:true}).click()
    ]);
    assert(post.ok());
    await go("Media");
    link=room.locator(".cut-asset").getByRole("link",{name:"Download"}).first();
    await link.waitFor({timeout:480000});
    report.video_seconds=(Date.now()-started)/1000;
    await studio.screenshot({path:safe("video-result.png")});
  }else{
  receipt("upload first frame");
  const input=id=>studio.locator("#comfy-"+id);
  await input("workflow").selectOption("image_to_video");
  await input("model").selectOption("wan22-ti2v-5b");
  await input("image").setInputFiles(reference);
  await input("prompt").fill(prompt);
  await input("length").selectOption("49");
  await expect(input("run")).toBeEnabled();
  await studio.screenshot({path:safe("video-reference.png")});
  receipt("generate video");
  const startTime=Date.now();
  await input("run").click();
  link=studio.locator("#result-panel a.download");
  try{await link.waitFor({timeout:480000})}catch(e){await studio.screenshot({path:safe("video-decision.png")});throw e}
  report.video_seconds=(Date.now()-startTime)/1000;
  await studio.screenshot({path:safe("video-result.png")});
  }
  const [file]=await Promise.all([studio.waitForEvent("download",{timeout:90000}),link.click()]);
  const name="caribbean.mp4";
  await file.saveAs(safe(name));
  const raw=readFileSync(safe(name));assert(raw.length>10000&&raw.subarray(4,8).toString()==="ftyp");
  report.files.push({name,bytes:raw.length,sha256:createHash("sha256").update(raw).digest("hex")});
  receipt("video saved");
}
try{
  const identity=process.env.IMAGE_STUDIO_TEST_ACCOUNT||"b";
  assert(["a","b"].includes(identity));
  await customer(signIn,identity);
  context=await browser.newContext({storageState:await auth.storageState(),viewport:{width:1440,height:950},
    acceptDownloads:true,...(mode==="--review"?{}:{recordVideo:{dir:join(out,"private-capture"),size:{width:1440,height:950}}})});
  await auth.close();
  page=await context.newPage();page.setDefaultTimeout(40000);
  if(phase282){
    report.entryErrors=[];
    const note=(r,status)=>{
      if(report.entryErrors.length>=25)return;
      const path=new URL(r.url()).pathname;
      const area=path.startsWith("/studio282/")?"preview":path==="/api/v1/public/pricing/quote"?"quote":null;
      if(area)report.entryErrors.push({area,status});
    };
    page.on("response",response=>{if(response.status()>=400)note(response,response.status())});
    page.on("requestfailed",request=>note(request,"network"));
  }
  await page.goto(site+(video?"/apps/video":"/apps/image"));
  receipt("account");
  const rows=(await get("instances")).instances;
  assert(rows.every(r=>["FAILED","TERMINATED"].includes(r.status)));
  prior=rows.map(r=>r.id);
  const balance=await get("billing/summary");credit=Number(balance.balance_usd);
  assert(Number(balance.open_usage_usd)===0&&Number(balance.available_after_open_usage_usd)>1&&credit>1);
  if(video)await videoAcceptance();
  else{
  receipt("hardware");
  const choice=page.locator(".image-hardware").filter({has:page.getByRole("heading",{name:"1 × RTX "+gpu,exact:true})});
  await expect(choice).toBeVisible({timeout:50000});
  if(phase282){
    await expect(page.locator(".image-hardware")).toHaveCount(4);
    await expect(choice.getByRole("link",{name:/Review/})).toBeVisible({timeout:30000});
    await page.locator(".app-journey .app-page-container").screenshot({path:safe("discovery.png")});
  }
  if(process.env.IMAGE_STUDIO_PACKAGE){
    assert(gpu==="5080"&&/^[01]$/.test(process.env.IMAGE_STUDIO_PACKAGE));
    const packages=choice.getByLabel("Available packages");
    if(await packages.count())await packages.selectOption({index:Number(process.env.IMAGE_STUDIO_PACKAGE)});
    else{
      await choice.locator(".is-packages").click();
      await choice.locator(".is-package").nth(Number(process.env.IMAGE_STUDIO_PACKAGE)).click();
    }
  }
  await expect(choice.getByRole("link",{name:/Review/})).toBeVisible({timeout:50000});
  await page.locator(".image-hardware-list").screenshot({path:safe("hardware.png")});
  const signed=page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&r.request().method()==="GET");
  await choice.getByRole("link",{name:/Review/}).click();
  const q=await (await signed).json();
  assert(q.quote_signature&&q.signature_expires_at>Date.now()/1000+15&&q.gpu_model==="NVIDIA GeForce RTX "+gpu);
  assert(q.configuration.gpu_count===1&&q.template_id==="comfyui-image"&&q.totals.per_hour_usd===rate);
  if(gpu==="5080"&&process.env.IMAGE_STUDIO_PACKAGE)
    assert(q.model_configuration_id.includes(process.env.IMAGE_STUDIO_PACKAGE==="1"?"rig3":"rig4"));
  await expect(page.locator(".review-summary h2")).toHaveText("Coresome Image Studio");
  report.signed=true;
  report.package={vcpus:q.configuration.vcpus,ram:q.configuration.memory_mb,ssd:q.configuration.storage_gib,
    profile:q.model_configuration_id,price:q.totals.per_hour_usd};
  const start=page.getByRole("button",{name:/Launch application|Launch Image Studio/});
  await expect(page.locator(".image-terms input")).toBeVisible();
  await expect(start).toBeDisabled();
  await page.locator(".review-summary").screenshot({path:safe("review.png")});
  if(phase282)await page.locator(".app-journey .app-page-container").screenshot({path:safe("confirmation.png")});
  if(mode!=="--review"){
    await page.getByLabel("Instance name").fill(label);
    await page.locator(".image-terms input").check();
    await expect(start).toBeEnabled();
    assert(q.signature_expires_at>Date.now()/1000+4);
    receipt("confirm");
    const deployed=page.waitForResponse(r=>r.url()===site+"/api/v1/instances"&&r.request().method()==="POST",{timeout:125000});
    submitted=true;await start.click();
    const res=await deployed,body=res.request().postDataJSON();
    assert(body.expected_quote_signature===q.quote_signature&&body.name===label&&body.image_studio_release==="image-28.2");
    assert.equal(body.model_id,"comfyui-image-flux2-klein-4b");
    report.decision=res.status();
    if(!res.ok()){report.code=(await res.json()).code;throw new Error("Launch declined")}
    id=(await res.json()).id;assert(id&&!prior.includes(id));report.launches++;
    receipt("provision");
    report.provision_seconds=await status("READY");
    const r=await mine();assert(r.template_id===q.template_id&&r.gpu.count===1&&r.gpu.model.endsWith("RTX "+gpu));
    receipt("open");
    await open();receipt("ready for attended review");
    if(phase282){
      const check=await import("./phase282-checks.mjs");
      await check[phase282]({studio,screen,element,button,report,receipt,safe,capture,stopStart,act});
      receipt("passed");
    }else await attend();
  }
  }
}catch(e){
  report.failed_stage=stage;
  if(phase282){
    if(studio&&!studio.isClosed())await studio.screenshot({path:safe("failed-editor.png")}).catch(()=>{});
    console.log("QA step",e.name,e.stack?.split("\n").filter(l=>l.includes("phase282-checks.mjs:")).map(l=>l.slice(-12)));
  }
  console.error("Acceptance interrupted",stage,e.name,e.stack?.split("\n").filter(l=>l.includes("phase28-production.mjs:")).map(l=>l.slice(-10)));
  process.exitCode=1;
}finally{
  try{await closeStudio()}catch{report.capture_incomplete=true}
  try{
    if(submitted){
      receipt("reconcile");
      if(phase282)await page.goto(site+"/docs",{waitUntil:"domcontentloaded",timeout:60000}).catch(()=>{});
      for(let n=0;n<65;n++){
        const row=await mine();
        if(!row){if(n>=4)break;await wait(3000);continue}
        if(["TERMINATED","FAILED"].includes(row.status)){report.final_state=row.status;break}
        if(!["TERMINATING","STOPPING","STARTING"].includes(row.status)){
          await page.evaluate(async key=>{
            const csrf=document.cookie.split("; ").find(s=>s.startsWith("coresome_csrf="))?.split("=")[1];
            await fetch("/api/v1/instances/"+encodeURIComponent(key)+"/terminate",{method:"POST",
              headers:{"X-CSRF-Token":decodeURIComponent(csrf),"Content-Type":"application/json"},
              body:JSON.stringify({acknowledge_data_loss:true})});
          },id);
        }
        await wait(5000);
      }
      if(id)assert(["TERMINATED","FAILED"].includes(report.final_state));
      // Settlement follows the host termination acknowledgement asynchronously.
      let funds;
      for(let attempt=0;attempt<24;attempt++){
        funds=await get("billing/summary");
        if(!funds.billable_reservation_count && Number(funds.open_usage_usd)===0)break;
        await wait(3000);
      }
      assert(!funds.billable_reservation_count);
      report.open_usage_usd=Number(funds.open_usage_usd);
      report.internal_credit_delta_usd=Number((credit-Number(funds.balance_usd)).toFixed(8));
      assert.equal(report.open_usage_usd,0);
    }
  }catch{report.reconcile_required=true;process.exitCode=1}
  try{await logout(page||signIn);report.logout=true}catch{report.logout=false;process.exitCode=1}
  await context?.close();await browser.close();receipt("closed");
}
