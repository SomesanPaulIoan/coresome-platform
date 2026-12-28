// Confirm a saved production QA project in a fresh customer session. Never launch, edit, stop or terminate a rental.
import {chromium,expect} from "@playwright/test";
import {get,customer,logout} from "./phase24-3-customer.mjs";
import {readFileSync,writeFileSync,existsSync} from "node:fs";
import {resolve,join} from "node:path";
import {setTimeout as wait} from "node:timers/promises";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
const out=resolve(process.argv[2]);
assert(process.argv.includes("--approved-qa")&&existsSync(join(out,"receipt.json")));
const title="FIRST LIGHT — CREATOR STUDIO PHASE 25";
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const auth=await browser.newContext();
const page=await auth.newPage();
let stage="login";
try{
  await customer(page,"b");
  const existing=async()=> (await get(page,"instances")).instances.filter(x=>/^qa251-[a-f0-9]{8}-[a-f0-9]{3}$/.test(x.name)&&
     x.gpu.count===4&&x.gpu.model.endsWith("RTX 4090")&&!["FAILED","TERMINATED"].includes(x.status));
  let rows=await existing();
  assert.equal(rows.length,1);
  const target=rows[0].id;
  stage="await restored allocation";
  console.log(stage);
  for(let n=0;n<200;n++) {
    const current=JSON.parse(readFileSync(join(out,"receipt.json")));
    if(current.final_export&&current.start_wait_seconds!==undefined)break;
    assert(!current.failed_stage&&!current.final_state);
    await wait(2000);
  }
  const receipt=JSON.parse(readFileSync(join(out,"receipt.json")));
  assert(receipt.final_export&&receipt.start_wait_seconds!==undefined);
  rows=await existing();
  assert(rows.length===1&&rows[0].id===target&&rows[0].status==="READY");
  stage="reopen";
  console.log(stage);
  const client=await browser.newContext({storageState:await auth.storageState(),viewport:{width:1440,height:1000},
    recordVideo:{dir:join(out,"private-recovery"),size:{width:1440,height:1000}}});
  const dash=await client.newPage();
  await dash.goto("https://coresome.eu/dashboard/instances/"+encodeURIComponent(target));
  const [s]=await Promise.all([client.waitForEvent("page"),dash.locator(".workspace-action-primary").filter({hasText:/Creator Studio/}).first().click()]);
  await s.locator(".cut-nav").waitFor();
  assert.equal(new URL(s.url()).origin,"https://jupyter.coresome.eu");
  stage="open existing project";
  const name=s.getByLabel("Project name",{exact:true});
  await expect(name).toHaveValue("Untitled project");
  await expect(s.locator(".cut-detail")).toContainText("/ 0 clips");
  s.once("dialog",async d=>{
    if(d.type()==="confirm"&&d.message()==="Discard unsaved project edits?")await d.accept();
    else await d.dismiss();
  });
  await s.locator(".cut-nav").getByRole("button",{name:"Projects",exact:true}).click();
  await s.locator(".cut-left").getByRole("button",{name:title,exact:true}).click();
  await expect(name).toHaveValue(title,{timeout:10000});
  await expect(s.locator(".cut-detail")).toContainText("/ 20 clips");
  await s.locator(".cut-nav").getByRole("button",{name:"Media",exact:true}).click();
  await s.screenshot({path:join(out,"restored.png")});
  stage="recheck bytes";
  const base=s.url().split(/[?#]/)[0].replace(/\/$/,"");
  const read=async path=>{
    const response=await s.request.get(base+"/proxy/api/creator/"+path,{maxRedirects:0,timeout:14000});
    assert(response.ok());return response.json();
  };
  const q=await read("queue");
  const match=q.projects.filter(p=>p.title===title);
  assert.equal(match.length,1);
  const p=await read("projects/"+match[0].id);
  assert.equal(p.timeline.clips.length,20);
  assert.equal(p.timeline.clips.filter(c=>c.track==="video").length,16);
  const exported=q.jobs.find(j=>j.kind==="timeline"&&j.state==="completed"&&j.settings.project_id===p.id);
  assert(exported&&/^api\/creator\/media\/[a-f0-9-]+\/video$/.test(exported.output.url));
  const response=await s.request.get(base+"/proxy/"+exported.output.url+"?download=1",{maxRedirects:0,timeout:26000});
  assert(response.ok());
  const file=await response.body();
  assert(file.equals(readFileSync(join(out,"First-Light.mp4"))));
  const digest=createHash("sha256").update(file).digest("hex");
  writeFileSync(join(out,"restored-timeline.json"),JSON.stringify({title,canvas:p.canvas,timeline:p.timeline,
    sources:q.jobs.filter(j=>j.kind==="video"&&j.settings.project_id===p.id).map(j=>({asset:j.id,seed:j.settings.seed})),
    output_sha256:digest},null,2));
  console.log("Restored correct timeline, all tracks and matching project export",file.length);
  await s.close();
  await s.video().saveAs(join(out,"verified-recovery.webm"));
  await client.close();
}catch(e){
  console.error(stage,e.name,e.stack.split("\n").filter(l=>l.includes("phase251-recovery.mjs:")).map(l=>l.slice(-10)));
  process.exitCode=1;
}finally{
  await logout(page).catch(()=>{});
  await browser.close();
}
