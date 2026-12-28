// A single signed Essential rental. Use only the named internal test wallet.
// No route interception, screenshots, traces, reusable browser state or customer identifiers in the receipt.
import {chromium,expect} from "@playwright/test";
import {customer,logout,get} from "./phase24-3-customer.mjs";
import {randomUUID} from "node:crypto";
import assert from "node:assert/strict";
import {setTimeout as wait} from "node:timers/promises";
assert(process.argv.includes("--internal-essential"));
const origin="https://coresome.eu", title="Phase 25 persistence", name="qa25-"+randomUUID().slice(0,12);
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({viewport:{width:1440,height:1000}});
const page=await context.newPage();
page.setDefaultTimeout(30000);
let stage="login",id,submitted=false,prior,credit;
const report={production:true,candidate_editor:false,launches:0};
const instances=async()=> (await get(page,"instances")).instances;
const summary=async()=> get(page,"billing/summary");
const clock=()=>Math.round(Date.now()/1000);
async function mine(){
  const rows=(await instances()).filter(r=>r.name===name&&!prior.includes(r.id));
  assert(rows.length<=1);
  if(!rows.length)return;
  const r=rows[0];
  if(id)assert.equal(r.id,id);
  id=r.id;
  return r;
}
async function status(wanted,deadline=300){
  const start=clock();
  do{
    const current=await mine();
    if(current?.status===wanted)return clock()-start;
    if(current?.status==="FAILED")throw new Error("Instance failed");
    await wait(4500);
  }while(clock()-start<deadline);
  throw new Error("Lifecycle timeout");
}
async function openStudio(){
  const action=page.locator(".workspace-action-primary").filter({hasText:/Creator Studio/}).first();
  await expect(action).toBeEnabled({timeout:50000});
  const ready=context.waitForEvent("page");
  await action.click();
  const studio=await ready;
  await studio.locator("#creator-studio-mode").waitFor({timeout:60000});
  assert.equal(new URL(studio.url()).origin,"https://jupyter.coresome.eu");
  await studio.locator("#creator-studio-mode").click();
  return studio;
}
try{
  await customer(page,"b");
  stage="verify idle QA account";
  const list=await instances();prior=list.map(r=>r.id);
  assert(list.every(r=>["FAILED","TERMINATED"].includes(r.status)));
  const funds=await summary();credit=Number(funds.balance_usd);
  assert(credit>1&&Number(funds.available_after_open_usage_usd)>1&&Number(funds.open_usage_usd)===0);
  stage="select Essential";
  await page.goto(origin+"/apps/video");
  const card=page.locator(".creator-tiers article").filter({hasText:"Creator Studio Essential"});
  await expect(card).toHaveCount(1);
  await expect(card.locator("select option:checked")).toContainText("1 × RTX 4090");
  const signed=page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&r.request().method()==="GET");
  await card.getByRole("link",{name:/Review signed quote/}).click();
  const q=await (await signed).json();
  assert(q.quote_signature&&q.signature_expires_at>Date.now()/1000+10&&q.gpu_model.endsWith("RTX 4090"));
  assert.equal(q.totals.per_hour_usd,.35);assert.equal(q.configuration.gpu_count,1);
  assert.equal(q.template_id,"comfyui-video");
  await expect(page.locator(".review-summary h2")).toContainText("TI2V 5B");
  const start=page.getByRole("button",{name:/Launch workspace/});
  await expect(start).toBeEnabled();
  await page.getByLabel("Instance name").fill(name);
  stage="launch";
  const deployed=page.waitForResponse(r=>r.url()===origin+"/api/v1/instances"&&r.request().method()==="POST");
  submitted=true;
  await start.click();
  const response=await deployed;
  const body=response.request().postDataJSON();
  assert(body.expected_quote_signature===q.quote_signature&&body.name===name);
  assert.equal(body.model_id,"comfyui-video-wan22-ti2v-5b");
  if(!response.ok()){
    report.decision=response.status();
    throw new Error("No launch confirmation");
  }
  id=(await response.json()).id;assert(id&&!prior.includes(id));
  Object.assign(report,{launches:1,rate:q.totals.per_hour_usd,signed:true,model:body.model_id});
  stage="provision";
  report.provision_wait_seconds=await status("READY");
  const r=await mine();
  assert.equal(r.template_id,q.template_id);
  assert.equal(r.gpu.count,1);assert(r.gpu.model.endsWith("RTX 4090"));
  stage="open Studio";
  let studio=await openStudio();
  stage="save";
  await studio.locator("#creator-project-title").fill(title);
  await studio.locator("#creator-story-idea").fill("A calm camera glides along the coast at dawn.");
  await studio.locator("#creator-save-project").click();
  await expect(studio.locator("#creator-project-select")).toContainText(title,{timeout:30000});
  await expect(studio.locator("#creator-save-project")).toBeEnabled({timeout:30000});
  await studio.waitForTimeout(1500);
  report.project_saved=true;
  stage="generation";
  await studio.locator("#creator-simple-mode").click();
  await studio.locator("#creator-prompt").fill("Aerial view of a tranquil emerald coastline at sunrise, slow forward glide, warm natural sunlight, soft ocean waves.");
  const began=clock();
  const [answer]=await Promise.all([
    studio.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/api/creator/jobs")&&r.request().method()==="POST"),
    studio.locator("#creator-generate").click()
  ]);
  assert(answer.ok());
  report.generation_accepted=true;
  await expect(studio.locator("#creator-screen video").first()).toBeVisible({timeout:220000});
  report.generation_wait_seconds=clock()-began;
  await studio.waitForFunction(()=>document.querySelector("#creator-screen video")?.videoHeight>0);
  report.decoded=true;
  await studio.close();
  stage="stop";
  await page.getByRole("button",{name:"Stop",exact:true}).first().click();
  await page.getByRole("button",{name:"Stop and keep files",exact:true}).click();
  report.stop_wait_seconds=await status("STOPPED");
  stage="start";
  await page.getByRole("button",{name:"Start",exact:true}).first().click();
  report.start_wait_seconds=await status("READY");
  stage="reopen";
  studio=await openStudio();
  await expect(studio.locator("#creator-project-select")).toContainText(title,{timeout:30000});
  const retained=studio.locator(".creator-job").getByRole("link",{name:"MP4"}).first();
  await expect(retained).toBeAttached({timeout:30000});
  const media=await studio.request.get(await retained.evaluate(link=>link.href),{maxRedirects:0});
  assert(media.ok() && (await media.body()).subarray(4,8).toString()==="ftyp");
  report.project_and_media_restored=true;
  await studio.close();
}catch(e){
  report.failed_stage=stage;
  console.error(stage,e.name,e.stack.split("\n").filter(l=>l.includes("phase25-production.mjs:")).map(l=>l.slice(-10)));
  process.exitCode=1;
}finally{
  try {
    if(submitted){
      for(let i=0;i<60;i++){
        const row=await mine();
        if(!row){if(i>=3)break;await wait(3000);continue;}
        if(["TERMINATED","FAILED"].includes(row.status)){report.final_state=row.status;break;}
        if(!["TERMINATING","STOPPING","STARTING"].includes(row.status)){
          await page.evaluate(async identifier=>{
            const csrf=document.cookie.split("; ").find(s=>s.startsWith("coresome_csrf="))?.split("=")[1];
            const response=await fetch("/api/v1/instances/"+encodeURIComponent(identifier)+"/terminate",{
              method:"POST",headers:{"X-CSRF-Token":decodeURIComponent(csrf),"Content-Type":"application/json"},
              body:JSON.stringify({acknowledge_data_loss:true})});
            return response.status;
          },id);
        }
        await wait(4000);
      }
      if(id)assert(["TERMINATED","FAILED"].includes(report.final_state));
      const funds=await summary();
      report.open_usage_usd=Number(funds.open_usage_usd);
      report.internal_credit_delta_usd=Number((credit-Number(funds.balance_usd)).toFixed(8));
      assert.equal(report.open_usage_usd,0);
    }
  }catch{report.reconcile_required=true;process.exitCode=1;}
  try {await logout(page);report.logout=true;}catch{report.logout=false;process.exitCode=1;}
  await browser.close();
  console.log(JSON.stringify(report,null,2));
}
