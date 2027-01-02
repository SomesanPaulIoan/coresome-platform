// Real, approved QA accounts only. No traces, session state, request bodies or URLs in evidence.
import {chromium,expect} from "@playwright/test";
import {customer,logout,get} from "./phase24-3-customer.mjs";
import {editorChecks} from "./creative-checks.mjs";
import {randomUUID} from "node:crypto";
import {existsSync,mkdirSync,writeFileSync,statSync} from "node:fs";
import {join,resolve} from "node:path";
import {setTimeout as wait} from "node:timers/promises";
import assert from "node:assert/strict";
const [, , directory,mode,archive,anchor]=process.argv;
const out=resolve(directory), site="https://coresome.eu", pro="mc-image281-pro-rig2-4090-1g";
const label="imagepro-"+randomUUID().slice(0,12);
const account=mode==="isolate"||mode==="catalog-b"?"b":"a";
assert(["create","isolate","restore","expired","catalog-a","catalog-b"].includes(mode));
if(["restore","isolate"].includes(mode))assert(statSync(archive).isFile());
if(mode==="create")assert(anchor&&statSync(anchor).isFile());
process.umask(0o077);
mkdirSync(out,{mode:0o700});
assert.equal(statSync(out).mode & 0o077,0);
const file=name=>join(out,name);
const report={mode,label,profile:pro,operations:[],downloads:[],launches:0,errors:[]};
let stage="login",id,prior,credit,submitted=false,studio,signedIn=false;
function log(phase){
  stage=phase;report.phase=phase;
  console.log(new Date().toISOString(),phase);
  writeFileSync(file("receipt.json"),JSON.stringify(report,null,2));
}
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({viewport:{width:1440,height:950},acceptDownloads:true});
const page=await context.newPage();
page.setDefaultTimeout(55000);
let checks;
async function owned(){
  const rows=id?[await get(page,"instances/"+encodeURIComponent(id))]:(await get(page,"instances")).instances.filter(x=>x.name===label&&!prior.includes(x.id));
  assert(rows.length<=1);
  if(!rows.length)return;
  const row=rows[0];assert(row.name===label&&!prior.includes(row.id)&&(!id||row.id===id));id=row.id;
  return row;
}
async function cross(){
  const guest=await browser.newPage();
  let active=false;
  try{
    await customer(guest,account==="a"?"b":"a");active=true;
    const r=await guest.request.get(site+"/api/v1/instances/"+encodeURIComponent(id),{maxRedirects:0});
    assert.equal(r.status(),404);
    report.crossAccountStatus=r.status();
  }finally{if(active)await logout(guest);await guest.close()}
}
async function inspect(){
  log("catalog");
  await page.goto(site+"/apps/image");
  const card=page.locator(".is-product");
  const radio=card.locator('input[name="image-edition"]');
  await expect(radio).toHaveCount(2,{timeout:65000});
  await expect(radio.first()).toBeChecked();
  const options=card.locator("#image-gpu option");
  report.essential=await options.allTextContents();
  assert(report.essential.some(t=>t.includes("4090")));
  await expect(card.locator(".is-included")).not.toContainText("Qwen");
  await radio.last().check();
  await expect(options).toHaveCount(1);
  await expect(card.locator("#image-gpu")).toHaveValue("NVIDIA GeForce RTX 4090");
  await expect(card.locator(".is-included")).toContainText("Qwen-Image-Edit-2511");
  const link=card.getByRole("link",{name:"Launch Image Studio",exact:true});
  await expect(link).toBeVisible({timeout:60000});
  await card.screenshot({path:file("pro.png"),animations:"disabled"});
  const [response]=await Promise.all([page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&new URL(r.url()).searchParams.get("model_configuration_id")===pro),link.click()]);
  const q=await response.json();
  assert(q.quote_signature&&q.signature_expires_at>Date.now()/1000+15&&q.gpu_model==="NVIDIA GeForce RTX 4090");
  assert(q.model_configuration_id===pro&&q.configuration.gpu_count===1&&q.template_id==="comfyui-image"&&Number(q.totals.per_hour_usd)===.35);
  report.package={vcpus:q.configuration.vcpus,ram:q.configuration.memory_mb,ssd:q.configuration.storage_gib,rate:q.totals.per_hour_usd};
  await expect(page.locator(".image-terms input")).toBeVisible();
  const start=page.locator(".image-review .review-total button.button").filter({hasText:"Launch Image Studio"});
  await expect(start).toBeDisabled();
  await expect(page.locator(".is-review-tools")).toContainText("Coresome Assets");
  if(mode.startsWith("catalog"))return;
  const instanceName=page.getByLabel("Instance name");
  await expect(instanceName).toHaveValue(/\S+/);
  await expect(instanceName).toHaveAttribute("aria-busy","false");
  await instanceName.fill(label);
  await page.locator(".image-terms input").check();
  await expect(start).toBeEnabled();
  assert(q.signature_expires_at>Date.now()/1000+5);
  log("confirm");
  await expect(instanceName).toHaveValue(label);
  await page.route(site+"/api/v1/instances",async route=>{
    const req=route.request();
    if(req.method()!=="POST")return route.continue();
    const data=req.postDataJSON();
    if(data.name!==label||data.model_configuration_id!==pro||data.gpu_count!==1||
       data.model_id!=="comfyui-image-flux2-klein-4b"||data.image_studio_release!=="image-28.2"){
      report.localMismatch={name:data.name!==label,configuration:data.model_configuration_id!==pro,
        count:data.gpu_count!==1,model:data.model_id!=="comfyui-image-flux2-klein-4b",release:data.image_studio_release!=="image-28.2"};
      return route.fulfill({status:400,json:{code:"QA_MISMATCH"}});
    }
    if(mode!=="expired")return route.continue();
    data.quote_signature_expires_at=Math.floor(Date.now()/1000)-120;
    return route.continue({postData:JSON.stringify(data)});
  });
  const launched=page.waitForResponse(r=>r.url()===site+"/api/v1/instances"&&r.request().method()==="POST",{timeout:125000});
  submitted=true;await start.click();
  const res=await launched,body=res.request().postDataJSON();
  report.decision=res.status();
  assert(body.name===label&&body.model_configuration_id===pro&&body.image_studio_release==="image-28.2");
  assert.equal(body.model_id,"comfyui-image-flux2-klein-4b");
  if(!res.ok()){
    const data=await res.json();
    report.code=String(data.code||data.error||"").replace(/[^A-Z_]/g,"").slice(0,64);
    assert(mode==="expired"&&res.status()===409&&report.code==="QUOTE_CHANGED");
    assert(!(await owned()));report.expiredRejected=true;
    return;
  }
  id=(await res.json()).id;assert(id&&!prior.includes(id));report.launches++;
  assert(mode!=="expired");
  log("provision");
  const begin=Date.now();
  const launch=page.locator(".workspace-action-primary").filter({hasText:/Image Studio|ComfyUI|Image Generation/i}).first();
  await expect(launch).toBeEnabled({timeout:340000});
  const row=await owned();
  assert(row.status==="READY"&&row.template_id===q.template_id&&row.gpu.count===1&&row.gpu.model.endsWith("RTX 4090"));
  report.provisionSeconds=(Date.now()-begin)/1000;
  if(mode==="create")await cross();
  log("open editor");
  [studio]=await Promise.all([context.waitForEvent("page"),launch.click()]);
  studio.setDefaultTimeout(40000);
  studio.on("pageerror",e=>report.errors.push(e.name));
  checks=editorChecks({studio,report,file,log,mode,archive,anchor});
  const {input,ctl,shot,create,restore}=checks;
  await expect(input("Project name")).toBeVisible({timeout:120000});
  assert.equal(new URL(studio.url()).origin,"https://jupyter.coresome.eu");
  await expect(ctl("Coresome Assets")).toBeVisible();
  const models=await input("Model").locator("option").allTextContents();
  assert.equal(models.length,4);assert(!models.some(v=>/unavailable/.test(v)));
  report.models=models;
  await shot("editor");
  if(mode==="create")await create();
  else await restore();
  if(mode==="restore"){
    // Exercise the real storage-only transition and revocation without exhausting the QA account.
    log("stop and revoke");
    const path=new URL(studio.url()).pathname.replace(/\/$/,"")+"/proxy/api/meta";
    const meta="https://jupyter.coresome.eu"+path;
    const before=await context.request.get(meta,{maxRedirects:0});
    assert(before.ok()&&(await before.json()).image_studio);
    await studio.close();
    await page.getByRole("button",{name:"Stop",exact:true}).first().click();
    await page.getByRole("button",{name:"Stop and keep files",exact:true}).click();
    await expect.poll(async()=>(await owned()).status,{timeout:240000,intervals:[3000,5000]}).toBe("STOPPED");
    const after=await context.request.get(meta,{maxRedirects:0});
    report.workspaceAfterStop=after.status();
    assert([401,403,404,410].includes(after.status()));report.stopped=true;
  }
  assert.deepEqual(report.errors,[]);
}
async function reconcile(){
  if(!submitted)return;
  log("reconcile");
  await page.goto(site+"/docs",{waitUntil:"domcontentloaded",timeout:60000}).catch(()=>{});
  for(let n=0;n<65;n++){
    let row;
    try{row=await owned()}catch{await wait(3000);continue}
    if(!row){if(n>=4)break;await wait(3000);continue}
    if(["TERMINATED","FAILED"].includes(row.status)){report.finalState=row.status;break}
    if(!["TERMINATING","STOPPING","STARTING"].includes(row.status)){
      await page.evaluate(async key=>{
        const csrf=document.cookie.split("; ").find(s=>s.startsWith("coresome_csrf="))?.split("=")[1];
        await fetch("/api/v1/instances/"+encodeURIComponent(key)+"/terminate",{method:"POST",
          headers:{"X-CSRF-Token":decodeURIComponent(csrf),"Content-Type":"application/json"},
          body:JSON.stringify({acknowledge_data_loss:true})});
      },id).catch(()=>{});
    }
    await wait(5000);
  }
  if(id)assert.equal(report.finalState,"TERMINATED");
  let funds;
  for(let attempt=0;attempt<30;attempt++){
    funds=await get(page,"billing/summary");
    if(!funds.billable_reservation_count&&Number(funds.open_usage_usd)===0)break;
    await wait(3000);
  }
  assert(!funds.billable_reservation_count);
  report.openUsage=Number(funds.open_usage_usd);
  report.creditDebit=Number((credit-Number(funds.balance_usd)).toFixed(8));
  assert.equal(report.openUsage,0);
  if(mode==="expired")assert.equal(report.creditDebit,0);
  if(id)assert(report.creditDebit>0);
}
try{
  await customer(page,account);signedIn=true;report.authenticated=true;
  const rows=(await get(page,"instances")).instances;
  assert(rows.every(r=>["FAILED","TERMINATED"].includes(r.status)));
  prior=rows.map(r=>r.id);
  const balance=await get(page,"billing/summary");credit=Number(balance.balance_usd);
  assert(!balance.billable_reservation_count&&Number(balance.open_usage_usd)===0&&Number(balance.available_after_open_usage_usd)>1&&credit>1);
  await inspect();report.completed=true;log("passed");
}catch(e){
  report.failedStage=stage;process.exitCode=1;
  console.log(stage,e.name,e.stack?.split("\n").filter(l=>l.includes("creative-live.mjs:")).map(l=>l.slice(-10)));
  if(studio&&!studio.isClosed()&&existsSync(out)&&checks)await checks.shot("failed").catch(()=>{});
}finally{
  await studio?.close().catch(()=>{});
  try{await reconcile()}catch{report.reconcileRequired=true;process.exitCode=1}
  if(signedIn)try{await logout(page);report.logout=true}catch{report.logout=false;process.exitCode=1}
  await context.close();await browser.close();log("closed");
}
