// Dedicated production QA only. Record from signed selection, with login and reusable cookies outside the capture.
import {mkdirSync,writeFileSync,existsSync,readFileSync} from "node:fs";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,expect} from "@playwright/test";
import {customer,logout,get} from "./phase24-3-customer.mjs";
import {campaigns,pack,transfer} from "./phase252-films.mjs";
import {randomUUID} from "node:crypto";
import assert from "node:assert/strict";
import {setTimeout as wait} from "node:timers/promises";
assert(process.argv.includes("--approved-qa"));
const out=resolve(process.argv[2]);
mkdirSync(out,{mode:0o700});
const campaign=process.argv.find(v=>v.startsWith("--film="))?.slice(7);
const film=campaigns[campaign];
const thermalProbe=process.argv.includes("--thermal-probe");
const enhancement=process.argv.includes("--enhancement-probe");
const hardware=process.argv.includes("--signed-hardware")||process.argv.includes("--signed-wan-hardware");
if(hardware)assert(enhancement&&["snow","ember","arc","glass","tide"].includes(campaign)&&!process.argv.includes("--parallel-30"));
const endurance=process.argv.includes("--parallel-30");
if(endurance)assert(enhancement&&["snow","arc"].includes(campaign));
const research=enhancement||process.argv.includes("--native-720");
if(enhancement){
  assert(["tide","glass","ember","snow","arc"].includes(campaign)&&!thermalProbe&&!process.argv.includes("--native-720"));
  (await import("./phase27-probe.mjs")).kit();
}
const restoreOnly=process.argv.includes("--verify-restored-clip");
if(restoreOnly)assert(campaign==="arc"&&!research&&!thermalProbe&&process.env.CORESOME_QA_TRANSFER);
if(research&&!enhancement)assert(["snow","cross"].includes(campaign)&&!thermalProbe);
if(thermalProbe)assert(!film&&!process.argv.includes("--verify-5080")&&!process.argv.includes("--verify-recovery"));
if(campaign)assert(Object.hasOwn(campaigns,campaign));
const origin="https://coresome.eu", title=film?.title??(process.argv.length===4?"FIRST LIGHT — CREATOR STUDIO PHASE 25":"Studio acceptance");
const mode=film?campaign:process.argv.includes("--verify-5080")?"blackwell":process.argv.includes("--verify-essential")?"essential":
  process.argv.includes("--verify-recovery")?"recovery":"founder";
const essential=film?film.count===1:mode==="essential";
const gpu=film?.gpu??(mode==="blackwell"?"RTX 5080":"RTX 4090"),count=film?.count??(essential?1:mode==="blackwell"?5:4);
const tier=essential?"Essential":"Pro";
const name=(thermalProbe?"qa253-":film?"qa252-":"qa251-")+randomUUID().slice(0,12);
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const auth=await browser.newContext();
const signIn=await auth.newPage();
await customer(signIn,hardware&&campaign==="glass"?"b":film?.qa??(mode==="blackwell"?"a":"b"));
const context=await browser.newContext({storageState:await auth.storageState(),viewport:{width:1440,height:1000},
    recordVideo:research||restoreOnly?undefined:{dir:join(out,"private-capture"),size:{width:1440,height:1000}},acceptDownloads:true});
await auth.close();
const page=await context.newPage();
page.setDefaultTimeout(30000);
let stage="login",id,submitted=false,prior,credit,studio;
const report={production:true,mode,gpu,count,launches:0,jobs:[],errors:[],thermalProbe};
function record(label){
  stage=label;
  console.log(new Date().toISOString(),stage);
  writeFileSync(join(out,"receipt.json"),JSON.stringify(report,null,2));
}
// Retry idempotent reads only. A transient dashboard failure must not
// replay a launch or abandon reconciliation of a known QA deployment.
const instances=async()=>{
  for(let n=0;;n++){
    const response=await page.request.get(origin+"/api/v1/instances",{maxRedirects:0,timeout:40000});
    if(response.ok())return (await response.json()).instances;
    if(n===4||![502,503,504].includes(response.status()))throw new Error("Instance status unavailable");
    await wait(6000*(n+1));
  }
};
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
async function dashboardAction(action){
  // An interrupted dashboard poll can leave a retry panel even after the
  // read-only customer status check succeeded. Never replay a mutation.
  const retry=page.getByRole("button",{name:"Try again",exact:true});
  for(let n=0;n<5;n++){
    if(await action.isVisible()&&await action.isEnabled())return;
    if(await retry.isVisible()){
      await retry.click();
      report.dashboard_retries=(report.dashboard_retries||0)+1;
    }
    await wait(2800);
  }
  if(!(await action.isVisible()))await page.reload({waitUntil:"domcontentloaded"});
  await expect(action).toBeEnabled({timeout:30000});
}
async function openStudio(){
  const action=page.locator(".workspace-action-primary").filter({hasText:hardware?/Creator Studio|ComfyUI|Video Generation|Image Generation/i:/Creator Studio/}).first();
  await dashboardAction(action);
  await expect(action).toBeEnabled({timeout:50000});
  const ready=context.waitForEvent("page");
  await action.click();
  const studio=await ready;
  try {
    if(hardware){
      await studio.locator("#app-tabs").waitFor({state:"attached",timeout:60000});
      const files=studio.locator("#creator-files-toggle");
      await studio.locator("#app-tabs:visible,#creator-files-toggle:visible,.cut-nav:visible").first().waitFor({timeout:40000});
      if(!await studio.locator("#app-tabs").isVisible()){
        if(await files.isVisible())await files.click();
        else await studio.locator(".cut-nav").getByRole("button",{name:"Workspace files",exact:true}).click();
      }
      await expect(studio.locator("#app-tabs")).toBeVisible({timeout:15000});
    }else await studio.locator(".cut-nav").waitFor({timeout:60000});
  }
  catch (error) {
    if(!research)await studio.screenshot({path:join(out,"open-failure.png")}).catch(()=>{});
    throw error;
  }
  assert.equal(new URL(studio.url()).origin,"https://jupyter.coresome.eu");
  return studio;
}
try{
  await page.goto(origin+"/apps/video");
  stage="verify idle QA account";
  const list=await instances();prior=list.map(r=>r.id);
  assert(list.every(r=>["FAILED","TERMINATED"].includes(r.status)));
  const funds=await summary();credit=Number(funds.balance_usd);
  assert(credit>1&&Number(funds.available_after_open_usage_usd)>1&&Number(funds.open_usage_usd)===0);
  let start,q;
  if(hardware){
    record("review signed hardware workspace");
    const {review}=await import("./phase271-quote.mjs");
    q=await review(page,gpu,count,film.rate);
    report.hardware_wizard=true;
    start=page.getByRole("button",{name:"Deploy instance",exact:true});
    await page.locator("#deployment-name").fill(name);
    await expect(start).toBeEnabled();
  }else{
  record("select "+tier);
  const cards=page.locator(".creator-tiers article");
  await expect(cards).toHaveCount(2);
  const card=cards.filter({hasText:"Creator Studio "+tier});
  const choice=card.locator(".studio-picker label").filter({hasText:count+" × "+gpu});
  await expect(choice).toHaveCount(1);
  const input=choice.getByRole("radio");
  const models=await input.getAttribute("data-models");
  assert(models.includes("TI2V"));
  if(!essential)assert(models.includes("I2V-A14B")&&models.includes("T2V-A14B"));
  await expect(input).toBeEnabled();
  await input.check();
  if(thermalProbe)await page.locator(".creator-tiers").screenshot({path:join(out,"selection.png")});
  await expect(card).toContainText("ACE-Step music");
  await expect(card).toContainText("Environmental sound synthesis");
  await page.waitForTimeout(1200);
  const signed=page.waitForResponse(r=>r.url().includes("/api/v1/public/pricing/quote?")&&r.request().method()==="GET");
  await card.getByRole("link",{name:/Launch Creator Studio/}).click();
  q=await (await signed).json();
  assert(q.quote_signature&&q.signature_expires_at>Date.now()/1000+10&&q.gpu_model.endsWith(gpu));
  assert.equal(q.totals.per_hour_usd,film?.rate??(essential?.35:mode==="blackwell"?1.35:1.40));assert.equal(q.configuration.gpu_count,count);
  assert.equal(q.template_id,"comfyui-video");
  await expect(page.locator(".review-summary h2")).toHaveText("Creator Studio "+tier);
  await expect(page.locator(".review-summary h3")).toHaveText(count+" × "+gpu);
  for(const model of models.split(" + "))await expect(page.locator(".review-summary")).toContainText(model);
  if(thermalProbe)await page.locator(".review-summary").screenshot({path:join(out,"quote.png")});
  start=page.getByRole("button",{name:/Confirm and launch/});
  await expect(start).toBeEnabled();
  await page.getByLabel("Instance name").fill(name);
  }
  assert(q.signature_expires_at>Date.now()/1000+5);
  record("launch");
  const deployed=page.waitForResponse(r=>r.url()===origin+"/api/v1/instances"&&r.request().method()==="POST");
  submitted=true;
  await start.click();
  const response=await deployed;
  const body=response.request().postDataJSON();
  assert(body.expected_quote_signature===q.quote_signature&&body.name===name);
  if(hardware)assert.equal(body.model_id,q.reviewedModel);
  else assert.equal(body.model_id,essential?"comfyui-video-wan22-ti2v-5b":"comfyui-video-wan22-t2v-a14b-fp8");
  if(!response.ok()){
    report.decision=response.status();
    throw new Error("No launch confirmation");
  }
  id=(await response.json()).id;assert(id&&!prior.includes(id));
  Object.assign(report,{launches:1,rate:q.totals.per_hour_usd,signed:true,model:body.model_id});
  record("provision");
  report.provision_wait_seconds=await status("READY");
  const r=await mine();
  assert.equal(r.template_id,q.template_id);
  assert.equal(r.gpu.count,count);assert(r.gpu.model.endsWith(gpu));
  record("open Studio");
  studio=await openStudio();
  studio.setDefaultTimeout(16000);
  if(restoreOnly){
    report.mode="verify-restored-clip";
    if(process.env.CORESOME_QA_FOREIGN)
      await transfer(studio,out,report,record,process.env.CORESOME_QA_FOREIGN,true);
    await transfer(studio,out,report,record,process.env.CORESOME_QA_TRANSFER);
    const clips=studio.locator('[data-track="video"] [data-clip]');
    await expect(clips).toHaveCount(7);
    await clips.first().click();
    await studio.locator(".cut-monitor").getByRole("button",{name:"Continue this shot",exact:true}).click();
    const left=studio.locator(".cut-left");
    await expect(left.locator(".cut-source small")).toContainText("Frame 18 ·",{timeout:30000});
    await expect(left.getByRole("combobox",{name:"Generation model",exact:true})).toHaveValue("wan22-i2v-a14b-fp8");
    await expect(left.locator(".cut-adapt")).toBeHidden();
    await studio.screenshot({path:join(out,"restored-clip.png")});
    await left.getByRole("button",{name:"Preview reference frame"}).click();
    await expect(studio.getByRole("dialog")).toContainText("Frame 18 of 49");
    await studio.screenshot({path:join(out,"restored-preview.png")});
    await studio.keyboard.press("Escape");
    await left.getByRole("combobox",{name:"Reference frame",exact:true}).selectOption("replace");
    await studio.locator(".grip-left").press("Home");
    await expect(left.getByRole("button",{name:"Upload image"})).toBeVisible();
    await studio.screenshot({path:join(out,"restored-uploader.png")});
    report.restored_trim=true;
    await studio.close();
    record("verified restored reference without a generation");
  }else if(enhancement){
    const {probe}=await import("./phase27-probe.mjs");
    report.mode="enhancement-research";
    await probe({page,studio,report,record,out,instance:r,wait,mine,campaign,endurance});
    await studio.close();
    record("end isolated enhancement research");
  }else if(research){
    const {technicalProbe}=await import("./phase254-probe.mjs");
    report.mode="native-research";
    await technicalProbe({page,studio,report,record,out,instance:r,wait,mine});
    await studio.close();
    record("end isolated research");
  }else{
    await exerciseStudio();
  }
  async function exerciseStudio(){
    const tools={studio,out,report,title,record,wait,pending:{},film};
    const workflow=pathToFileURL(resolve("web/e2e/phase251-workflow.mjs"));
    for(let trial=0;trial<5;trial++){
      try {
        await (await import(workflow+"?attempt="+trial)).create(tools);
        if(film&&!report.archive&&await studio.locator("#creator-transfer:not(.hidden)").count())
          await pack(studio,out,report,record);
        break;
      } catch(error) {
        const line=error.stack?.split("\n").find(x=>x.includes("phase251-workflow.mjs"))?.split(":").slice(-2).join(":");
        report.errors.push({stage,line,kind:error.name});
        await studio.screenshot({path:join(out,"check-"+trial+".png")}).catch(()=>{});
        if(thermalProbe)throw error;
        record("workflow requires review "+trial);
        const resume=join(out,"proceed-"+trial);
        for(let t=0;t<66&&!existsSync(resume);t++)await wait(3000);
        if(!existsSync(resume)||trial===4)throw error;
      }
    }
    if(thermalProbe){
      assert.equal(report.jobs.length,1);
      assert.equal(report.jobs[0].output_frames,49);
    }else assert(report.final_export);
    await studio.close();
    await studio.video().saveAs(join(out,"studio.webm"));
    record("stop");
    await dashboardAction(page.getByRole("button",{name:"Stop",exact:true}).first());
    await page.getByRole("button",{name:"Stop",exact:true}).first().click();
    await page.getByRole("button",{name:"Stop and keep files",exact:true}).click();
    report.stop_wait_seconds=await status("STOPPED");
    record("start");
    await dashboardAction(page.getByRole("button",{name:"Start",exact:true}).first());
    await page.getByRole("button",{name:"Start",exact:true}).first().click();
    report.start_wait_seconds=await status("READY");
    record("reopen");
    studio=await openStudio();
    await studio.waitForTimeout(3000);
    const titleField=studio.getByLabel("Project name",{exact:true});
    if(await titleField.inputValue()!==title) {
      await studio.locator(".cut-nav").getByRole("button",{name:"Projects",exact:true}).click();
      await studio.locator(".cut-left").getByRole("button",{name:title,exact:true}).click();
    }
    await expect(titleField).toHaveValue(title,{timeout:35000});
    await expect(studio.locator('[data-track="video"] [data-clip]').first()).toBeVisible();
    if(!thermalProbe){
      await studio.locator(".cut-nav").getByRole("button",{name:"Queue",exact:true}).click();
      const link=studio.locator(".creator-job").getByRole("link",{name:"MP4",exact:true}).first();
      await expect(link).toBeAttached({timeout:30000});
      const retained=await studio.request.get(await link.evaluate(l=>l.href),{maxRedirects:0});
      assert(retained.ok() && (await retained.body()).equals(readFileSync(join(out,film?"Film.mp4":"First-Light.mp4"))));
    }
    report.project_and_media_restored=true;
    await studio.screenshot({path:join(out,"reopened.png")});
    if(film&&process.env.CORESOME_QA_FOREIGN)
      await transfer(studio,out,report,record,process.env.CORESOME_QA_FOREIGN,true);
    if(film&&process.env.CORESOME_QA_TRANSFER)
      await transfer(studio,out,report,record,process.env.CORESOME_QA_TRANSFER);
    if(film&&process.env.CORESOME_QA_ADDITIONAL){
      const extra={}, folder=join(out,"additional");
      mkdirSync(folder,{recursive:true});
      await transfer(studio,folder,extra,record,process.env.CORESOME_QA_ADDITIONAL);
      report.additional_transfer=extra.transfer;
    }
    await studio.close();
    await studio.video().saveAs(join(out,"recovery.webm"));
    record("customer acceptance passed");
  }
}catch(e){
  report.failed_stage=stage;
  if(!enhancement)await studio?.screenshot({path:join(out,"studio-failure.png")}).catch(()=>{});
  if(!research)await page.screenshot({path:join(out,"account-failure.png")}).catch(()=>{});
  console.error(stage,e.name,e.stack.split("\n").filter(l=>l.includes("phase251-production.mjs:")).map(l=>l.slice(-10)));
  process.exitCode=1;
}finally{
  try {
    if(submitted){
      for(let i=0;i<60;i++){
        let row;
        try {row=await mine();}
        catch(e){
          if(!hardware||!id||i>=5)throw e;
          await wait(3000);continue;
        }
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
  await page.close().catch(()=>{});
  await context.close();
  if(!research&&!restoreOnly)await page.video().saveAs(join(out,"deployment.webm"));
  await browser.close();
  record("closed admission");
  console.log(JSON.stringify(report,null,2));
}
