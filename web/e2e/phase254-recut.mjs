// Reopen one existing, owner-authenticated mountain acceptance project.
// Only the matching retained QA workspace may resume, on its original signed terms.
import {chromium,expect} from "@playwright/test";
import {get,customer,logout} from "./phase24-3-customer.mjs";
import {inspectArchive,pack} from "./phase252-films.mjs";
import {readFileSync,writeFileSync,mkdirSync} from "node:fs";
import {createHash} from "node:crypto";
import {join,resolve} from "node:path";
import assert from "node:assert/strict";
assert(process.argv.includes("--existing-qa"));
const source=resolve(process.argv[2]),out=resolve(process.argv[3]);
const old=JSON.parse(readFileSync(join(source,"receipt.json")));
assert(old.production&&old.mode==="snow"&&old.launches===1&&old.signed&&old.final_export);
const archive=inspectArchive(readFileSync(join(source,"Edit.csproject")));
assert.equal(archive.project.title,"LIGHT OVER THE RIDGE");
const original=readFileSync(join(source,"Film.mp4"));
mkdirSync(out,{mode:0o700});
const report={same_workspace:false,source:old.archive.sha256},record=label=>{
  console.log(new Date().toISOString(),label);
  writeFileSync(join(out,"receipt.json"),JSON.stringify(report,null,2));
};
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const auth=await browser.newContext(),account=await auth.newPage();
let studio,context,phase;
try{
  record("verify original production QA customer");
  account.on("response",response=>{
    if(new URL(response.url()).pathname==="/api/v1/auth/login")record("QA sign in response "+response.status());
  });
  account.setDefaultTimeout(75000);await customer(account,"b");
  let list;
  for(let i=0;i<15&&!list;i++){
    const response=await account.request.get("https://coresome.eu/api/v1/instances",{maxRedirects:0,timeout:40000}).catch(()=>null);
    if(response?.ok())list=await response.json();
    else {record("retry instance status "+response?.status());await account.waitForTimeout(6000);}
  }
  const ready=list.instances.filter(x=>["READY","STOPPED","STARTING"].includes(x.status));
  assert.equal(ready.length,1);
  const [r]=ready;
  assert(/^qa252-[a-f0-9]{8}-[a-f0-9]{3}$/.test(r.name)&&r.template_id==="comfyui-video"&&r.gpu.count===4&&r.gpu.model.endsWith("RTX 4090"));
  context=await browser.newContext({storageState:await auth.storageState(),viewport:{width:1440,height:1000},
    recordVideo:{dir:join(out,"private-capture"),size:{width:1440,height:1000}},acceptDownloads:true});
  const page=await context.newPage();
  await page.goto("https://coresome.eu/dashboard/instances/"+encodeURIComponent(r.id));
  if(r.status!=="READY"){
    let sent=r.status==="STARTING";
    let confirmed=false;
    for(let i=0;i<80;i++){
      const detail=await get(account,"instances/"+encodeURIComponent(r.id)).catch(()=>null);
      if(!detail){await page.waitForTimeout(8000);continue;}
      assert.equal(detail.id,r.id);
      if(detail.status==="READY"){confirmed=true;break;}
      if(!sent&&detail.status==="STOPPED"&&detail.restart_availability?.compatible){
        const quote=detail.restart_availability,funds=await get(account,"billing/summary");
        assert(quote.price_snapshot_preserved&&!quote.price_confirmation_required&&
          quote.required_gpu_count===4&&Number(funds.available_after_open_usage_usd)>1);
        record("resume retained QA instance after scheduler clearance");
        const response=page.waitForResponse(resp=>resp.request().method()==="POST"&&new URL(resp.url()).pathname.endsWith("/"+r.id+"/start"));
        await page.getByRole("button",{name:"Start instance",exact:true}).click();
        const result=await response;
        if(!result.ok()){report.start_response=result.status();record("scheduler declined");throw Error("Check capacity");}
        sent=true;
      }
      await page.waitForTimeout(6000);
    }
    assert(confirmed);
    record("retained instance ready");
    await page.reload({waitUntil:"domcontentloaded"});
  }
  const action=page.locator(".workspace-action-primary").filter({hasText:"Creator Studio"}).first();
  for(let n=0;n<10&&!studio;n++){
    if(await action.isEnabled({timeout:11000}).catch(()=>false)){
      const [opened]=await Promise.all([context.waitForEvent("page",{timeout:32000}).catch(()=>null),action.click()]);
      studio=opened;
    }
    if(!studio){
      record("waiting for dashboard connection");
      await page.waitForTimeout(10000);
      await page.reload({waitUntil:"domcontentloaded"});
    }
  }
  assert(studio);
  record("reopen original project");
  const s=studio;
  s.setDefaultTimeout(32000);
  const button=(name,root=s)=>root.getByRole("button",{name,exact:true}).first();
  const nav=s.locator(".cut-nav");
  const room=s.locator(".cut"),insp=s.locator(".cut-inspector");
  const title=s.getByLabel("Project name",{exact:true});
  await nav.waitFor({timeout:60000});
  await page.close();
  await s.waitForTimeout(3000);
  if(await title.inputValue()!==archive.project.title){
    await button("Projects",nav).click();
    await button(archive.project.title,room.locator(".cut-left")).click();
  }
  await expect(title).toHaveValue(archive.project.title,{timeout:45000});
  const base=s.url().split(/[?#]/)[0].replace(/\/$/,"");
  assert.equal(new URL(base).origin,"https://jupyter.coresome.eu");
  await button("Queue",nav).click();
  const link=s.locator(".creator-job").getByRole("link",{name:"MP4",exact:true}).first();
  await expect(link).toBeAttached({timeout:30000});
  if(process.env.CORESOME_QA_VERIFIED_CUT){
    const checked=JSON.parse(readFileSync(process.env.CORESOME_QA_VERIFIED_CUT));
    assert(checked.source===old.archive.sha256&&checked.same_workspace&&checked.project_and_media_restored);
    report.first_cut_already_checked=true;
  }else{
    const earlier=await s.request.get(await link.evaluate(l=>l.href),{maxRedirects:0,timeout:180000});
    assert(earlier.ok()&&(await earlier.body()).equals(original));
    report.project_and_media_restored=true;
  }
  report.same_workspace=true;
  record("confirmed recovered timeline");
  await s.screenshot({path:join(out,"reopened.png")});
  await button("Generate",nav).click();
  const clips=s.locator('[data-track="video"] [data-clip]');
  await expect(clips).toHaveCount(7);
  const select=async index=>{
    const sorted=await clips.evaluateAll(list=>list.sort((a,b)=>parseFloat(a.style.left)-parseFloat(b.style.left)).map(b=>b.dataset.clip));
    assert.equal(sorted.length,7);
    await room.locator('[data-clip="'+sorted[index]+'"]').click();
    await expect(insp.getByLabel("Start frame").first()).toHaveValue(String([0,18,49,98,147,196,245][index]));
  };
  let changed=false;
  const set=async (label,value)=>{
    const f=insp.getByLabel(label).first();
    if(await f.inputValue()!==String(value)){
      changed=true;await f.fill(String(value));await f.blur();
      await s.waitForTimeout(300);
    }
    await expect(f).toHaveValue(String(value));
  };
  record("check split point and restore full bridge to second shot");
  await select(0);await set("Trim start",0);
  await select(1);await set("Fade out",0);await set("Length (frames)",31);
  await select(6);await set("Length (frames)",47);await set("Fade out",9);
  await s.locator('[data-track="music"] [data-clip]').click();
  await set("Length (frames)",292);
  if(changed)await expect(s.locator("#creator-save-state")).toHaveText("Saved",{timeout:35000});
  await select(0);
  await s.screenshot({path:join(out,"revision.png")});
  record("review revised cut");
  await button("Play",room).click();await s.waitForTimeout(19500);
  await button("Export MP4",room).click();
  const dialog=s.locator(".cut-export");
  await dialog.getByRole("combobox",{name:"Resolution",exact:true}).selectOption("1080");
  await dialog.getByRole("combobox",{name:"Frame rate",exact:true}).selectOption("24");
  await dialog.getByLabel("Output name",{exact:true}).fill("Light over the Ridge");
  const res=s.waitForResponse(r=>new URL(r.url()).pathname.endsWith("/api/creator/projects/export-timeline")&&r.request().method()==="POST");
  await button("Queue MP4",dialog).click();
  const accepted=await res;
  assert(accepted.ok());
  const {id}=await accepted.json();
  await button("Queue",nav).click();
  report.phases=[];
  for(let i=0;i<120;i++){
    const response=await s.request.get(base+"/proxy/api/creator/jobs/"+encodeURIComponent(id),{maxRedirects:0});
    assert(response.ok());
    const job=await response.json();
    if((job.operation||job.state)!==phase){
      phase=job.operation||job.state;
      report.phases.push({name:phase,observed_at:Date.now()/1000});record(phase);
    }
    if(job.state==="completed"){
      assert.equal(job.output.frames,438);
      assert(job.output.exported_audio&&job.output.width===1920&&job.output.height===1080);
      let content;
      for(let attempt=0;attempt<3&&!content;attempt++){
        const movie=await s.request.get(base+"/proxy/"+job.output.url+"?download=1",{maxRedirects:0,timeout:180000}).catch(()=>null);
        if(movie?.ok())content=await movie.body();
        else await s.waitForTimeout(6000);
      }
      assert(content);
      writeFileSync(join(out,"Film.mp4"),content);
      report.final_export={file:"Film.mp4",sha256:createHash("sha256").update(content).digest("hex"),
        created:job.created_at,started:job.started_at,finished:job.finished_at,elapsed_seconds:job.finished_at-job.started_at,
        output_frames:job.output.frames,output_width:job.output.width,output_height:job.output.height,output_fps:job.output.fps};
      await s.screenshot({path:join(out,"delivery.png")});
      break;
    }
    assert(!["cancelled","failed"].includes(job.state));await s.waitForTimeout(3000);
  }
  assert(report.final_export);
  report.jobs=old.jobs.filter(j=>j.file!=="Film.mp4");
  await pack(s,out,report,record);
  assert.equal(report.archive.delivery,report.final_export.sha256);
  record("revised project and export verified");
}catch(error){
  if(studio)await studio.screenshot({path:join(out,"review.png")}).catch(()=>{});
  console.error(error.name,error.stack.split("\n").filter(l=>l.includes("phase254-recut.mjs:")).map(l=>l.slice(-10)));
  process.exitCode=1;
}finally{
  if(studio){await studio.close();await studio.video().saveAs(join(out,"studio.webm"));}
  if(context)await context.close();
  await logout(account).catch(()=>{});
  await browser.close();
}
