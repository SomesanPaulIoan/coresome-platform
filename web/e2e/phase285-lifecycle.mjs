// Test real compiled pages against the same transitions on disposable service projections.
// No requests may reach the network. The previous build is expected to reproduce the bug.
import {chromium, firefox, webkit, expect} from "@playwright/test";
import {mkdirSync, readFileSync, writeFileSync, existsSync} from "node:fs";
import {resolve, join} from "node:path";
import assert from "node:assert/strict";
const [, , mode, engine, dist, fixture, out] = process.argv;
const before = mode === "before", root = resolve(dist);
assert(["before","after"].includes(mode) && ["chrome","firefox","webkit"].includes(engine));
const records = JSON.parse(readFileSync(fixture));
const catalog = JSON.parse(readFileSync(process.argv[7]));
const packages = catalog.models.flatMap(model=>model.configurations.map(row=>({model,row})));
assert(packages.length && packages.every(p=>p.row.creative_workspace.editor));
const browser = engine==="chrome" ? await chromium.launch({channel:"chrome",args:["--disable-gpu"]}) : await ({firefox,webkit})[engine].launch();
const page = await browser.newPage({viewport:{width:1440,height:940}});
page.setDefaultTimeout(5000);
const origin="https://studio.test";
let current, cursor=0, submissions=0;
const report={mode,engine,version:browser.version(),checks:[],errors:[]};
mkdirSync(out,{recursive:true});
page.on("pageerror",err=>report.errors.push(err.message));
await page.addInitScript(()=>{
  window.EventSource = class extends EventTarget {
    static OPEN=1;
    readyState=1;
    constructor(){super(); window.stream=this; setTimeout(()=>this.dispatchEvent(new Event("open")),0);}
    close(){this.readyState=2;}
  };
});
const user={role:"customer",status:"APPROVED",email_verified:true,can_deploy:true,
  display_name:"Studio QA",email:"studio@example.test"};
await page.route("**/*",async route=>{
  const req=route.request(), url=new URL(req.url()), path=url.pathname;
  if(url.origin!==origin) return route.abort();
  const reply=json=>route.fulfill({json});
  if(path==="/api/v1/auth/session") return reply({authenticated:true,user});
  if(path==="/api/v1/public/apps") return reply({apps:[{id:"comfyui-video",name:"ComfyUI"}]});
  if(path.endsWith("/models")) return reply(catalog);
  if(path==="/api/v1/instance-names") return reply({name:"showreel",reservation_token:"fixture"});
  if(path.endsWith("/pricing/quote")){
    const {row}=packages.find(p=>p.row.configuration_id===url.searchParams.get("model_configuration_id"));
    return reply({...row,model_configuration_id:row.configuration_id,quote_signature:"fixture",
      signature_expires_at:Date.now()/1000+120, configuration:{gpu_count:row.gpu_count,
        vcpus:row.included_vcpus,memory_gib:row.included_memory_gib,storage_gib:row.included_storage_gib},
      totals:{per_hour_usd:row.hourly_usd},stopped_totals:{per_hour_usd:0}});
  }
  if(path==="/api/v1/billing/summary") return reply(records.image.billing);
  if(path==="/api/v1/billing/profiles") return reply({profiles:[]});
  if(path==="/api/v1/instances") return reply({instances:Object.values(records).map(r=>r.READY)});
  if(path==="/api/v1/instances/"+current.id) return reply(current);
  if(path.endsWith("/metrics")) return reply({deployment_id:current.id,metrics:[],gpu:[],refresh_after_s:60});
  if(req.method()==="POST" && /\/(stop|start|restart)$/.test(path)){
    const action=path.split("/").pop();
    current=record(current.id.slice(5),{stop:"STOPPING",start:"STARTING",restart:"RESTARTING"}[action]);
    return reply(action==="restart"?{deployment_id:current.id}:current);
  }
  if(path.endsWith("/terminate") && req.method()==="POST"){
    submissions++;
    assert.equal(req.postDataJSON().acknowledge_data_loss,true);
    await new Promise(done=>setTimeout(done,610));
    current=record(current.id.slice(5),"TERMINATING");
    return reply(current);
  }
  if(path.includes("/notifications")) return reply({notifications:[],unread_count:0});
  if(path.startsWith("/api/")) return route.fulfill({status:404,json:{}});
  const file=resolve(root,(path.startsWith("/dashboard")||path.startsWith("/apps/"))?"index.html":"."+path);
  assert(file.startsWith(root+"/"));
  return existsSync(file)?route.fulfill({path:file}):route.fulfill({status:404});
});
const products={image:["Coresome Image Studio","Open Image Studio"],video:["Coresome Creator Studio","Open Creator Studio"],standalone:["ComfyUI","Open ComfyUI"]};
const labels={REQUESTING:"Reserving resources",PROVISIONING:"Preparing workspace",READY:"Application ready",
  STOPPING:"Stopping workspace",STOPPED:"Workspace stopped",STARTING:"Starting workspace",RESTARTING:"Restarting workspace",
  INTERRUPTED:"Workspace interrupted",TERMINATING:"Removing workspace",TERMINATED:"Workspace deleted",FAILED:"Workspace failed"};
const launch=page.locator(".workspace-action-primary");
const record=(kind,status)=>({...records[kind][status], updated_at:new Date(Date.now()+ ++cursor).toISOString()});
async function capture(file){
  await page.evaluate(()=>document.fonts.ready);
  await page.screenshot({path:join(out,mode+"-"+file+".png"),animations:"disabled"});
}
async function theme(value){
  if(await page.evaluate(()=>document.documentElement.dataset.theme)!==value)
    await page.locator(".app-header .theme-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("data-theme",value);
}
async function event(name,data){
  await page.evaluate(({name,data})=>window.stream.dispatchEvent(new MessageEvent(name,{data:JSON.stringify(data)})),{name,data});
}
async function visit(kind,status,t){
  current=record(kind,status);
  await page.goto(origin+"/dashboard/instances/"+current.id);
  await launch.waitFor();
  await page.waitForFunction(()=>window.stream?.readyState===1);
  await theme(t);
  await check(kind,status,t);
}
async function change(kind,status,t){
  current=record(kind,status);
  await event("lifecycle",{...current,deployment_id:current.id,event_id:cursor});
  await check(kind,status,t);
}
async function check(kind,status,t){
  await expect(page.locator(".instance-title-row")).toContainText(status);
  if(before) return;
  const [name,action]=products[kind];
  await expect(page.locator(".instance-topline")).toContainText(name);
  await expect(page).toHaveTitle(name+" · "+current.name);
  await expect(launch).toContainText(action);
  await expect(launch).toContainText(labels[status]);
  if(status==="READY") await expect(launch).toBeEnabled();
  else {
    await expect(launch).toBeDisabled();
    await expect(page.locator(".instance-page")).not.toContainText(/Instance ready|Starting application|Application ready/i);
    if(status!=="STOPPED") await expect(page.locator(".workspace-action:enabled")).toHaveCount(0);
    else if(current.workspace.files_without_compute){
      await expect(page.locator(".workspace-action").filter({hasText:"File Manager"})).toBeEnabled();
      await expect(page.locator(".workspace-action").filter({hasText:"Terminal"})).toBeDisabled();
    }
  }
  if(kind!=="standalone") await expect(page.locator(".instance-page")).not.toContainText(/ComfyUI|FLUX\.2 Klein|Wan 2\.2 TI2V/);
  if(status==="TERMINATING"||status==="TERMINATED") await expect(page.getByRole("button",{name:"Terminate",exact:true})).toHaveCount(0);
  report.checks.push([kind,t,status]);
}
try{
  for(const t of ["light","dark"]){
    for(const kind of Object.keys(products)){
      await visit(kind,"PROVISIONING",t);
      await change(kind,"READY",t);
      if(before) await expect(page.locator(".instance-page")).toContainText("Instance ready");
      await capture(kind+"-ready-"+t);
      await change(kind,"TERMINATING",t);
      if(before) {
        await expect(page.locator(".instance-page")).toContainText("Starting application");
        await expect(page.locator(".instance-page")).toContainText("Instance ready");
        report.checks.push([kind,t,"reproduced"]);
      } else {
        await event("snapshot",{event_cursor:cursor-1,instances:[records[kind].READY]});
        await event("lifecycle",{...records[kind].READY,event_id:++cursor,deployment_id:current.id});
        await check(kind,"TERMINATING",t);
      }
      await capture(kind+"-terminating-"+t);
      if(before) continue;
      await change(kind,"TERMINATED",t);
      if(kind==="image") await capture("image-terminated-"+t);
      await visit(kind,"REQUESTING",t);
      for(const status of ["PROVISIONING","READY","STOPPING","STOPPED","STARTING","READY","RESTARTING","READY","INTERRUPTED","FAILED"]){
        await change(kind,status,t);
        if(kind==="image" && !["READY","PROVISIONING"].includes(status)) await capture(kind+"-"+status.toLowerCase()+"-"+t);
      }
    }
    await page.goto(origin+"/dashboard/instances");
    await expect(page.getByText("mountain-light",{exact:true}).first()).toBeVisible();
    if(!before) for(const [name] of Object.values(products)) await expect(page.locator("main")).toContainText(name);
    await capture("instances-"+t);
    if(!before) {
      const row=page.locator("tr").filter({hasText:"mountain-light"});
      await expect(row.getByRole("button",{name:/Open Image Studio/})).toBeEnabled();
      await event("lifecycle",{...record("image","TERMINATING"),deployment_id:"demo-image",event_id:cursor});
      await expect(row.getByRole("button",{name:/Open Image Studio/})).toBeDisabled();
      await expect(row).toContainText("Removing workspace");
    }
    for(const {model,row} of packages.filter(p=>p.row.available)){
      const params=new URLSearchParams({app:model.template_id,model:model.id,selection:row.id,view:"studio"});
      await page.goto(origin+"/apps/deploy?"+params);
      await page.locator(".review-total .apps-review-price").waitFor();
      if(!before){
        await expect(page.locator(".review-heading h2")).toHaveText(products.video[0]);
        await expect(page).toHaveTitle(products.video[0]+" · Review deployment");
      }
      await capture("confirmation-video-"+row.creative_workspace.tier+"-"+t);
    }
  }
  if(!before){
    for(const kind of Object.keys(products)){
      await visit(kind,"READY","dark");
      await page.getByRole("button",{name:"Stop",exact:true}).click();
      await expect(page.getByRole("dialog")).toContainText(products[kind][0]);
      await capture(kind+"-stop-confirmation-dark");
      await page.getByRole("button",{name:"Stop and keep files"}).click();
      await check(kind,"STOPPING","dark");
      await change(kind,"STOPPED","dark");
      await page.getByRole("button",{name:/^Start( instance)?$/}).click();
      await check(kind,"STARTING","dark");
      await change(kind,"READY","dark");
      await page.getByRole("button",{name:"Restart",exact:true}).click();
      await check(kind,"RESTARTING","dark");
      await change(kind,"READY","dark");
    }
    await visit("image","READY","light");
    const unavailable=structuredClone(current);
    unavailable.workspace.application.available=false;
    await event("snapshot",{event_cursor:++cursor,instances:[unavailable]});
    await expect(launch).toBeDisabled();
    await expect(launch).toContainText("Application unavailable");
    await event("snapshot",{event_cursor:++cursor,instances:[current]});
    await expect(launch).toBeEnabled();
    await page.getByRole("button",{name:"Terminate",exact:true}).click();
    await page.locator(".confirm-check input").check();
    await page.locator("#terminate-name").fill(current.name);
    await page.getByRole("button",{name:"Terminate permanently"}).evaluate(b=>{b.click(); b.click();});
    await check("image","TERMINATING","light");
    assert.equal(submissions,1);
    report.terminationRequests=submissions;
    await page.goto(origin+"/dashboard/billing");
    await expect(page.locator("main")).toContainText(products.image[0]);
    await page.getByText(products.image[0],{exact:true}).first().scrollIntoViewIfNeeded();
    await capture("billing-light");
    const usage=page.locator(".billing5-history-card").filter({has:page.locator("#section-usage")});
    await expect(usage).toContainText(products.image[0]);
    await usage.scrollIntoViewIfNeeded();
    await capture("usage-light");
  }
  assert.deepEqual(report.errors,[]);
  console.log(mode,engine,report.checks.length,"checks");
} catch(e){
  console.log(report.errors, (await page.locator("body").innerText()).slice(0,1200));
  throw e;
} finally {
  writeFileSync(join(out,"result.json"),JSON.stringify(report,null,2));
  await browser.close();
}
