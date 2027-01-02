// Editor actions shared by the CPU replay and the physical QA run.
import {expect} from "@playwright/test";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {setTimeout as wait} from "node:timers/promises";
import assert from "node:assert/strict";
const qwen="qwen-image-edit-2511-fp8mixed", flux="flux2-klein-4b";
export function editorChecks({studio,report,file,log,mode,archive,anchor}){
const screen=()=>studio.locator(".screen");
const ctl=name=>screen().getByRole("button",{name,exact:true});
const click=name=>ctl(name).click();
const input=name=>screen().getByLabel(name,{exact:true});
const title=name=>screen().getByText(name,{exact:true});
const rights=async()=>{const c=screen().getByLabel(/I have the rights/).first();if(await c.isVisible())await c.check()};
const shot=async n=>{await wait(450);await screen().screenshot({path:file(n+".png"),animations:"disabled"})};
const save=async()=>{await click("Save");await expect(screen().locator(".save")).toHaveText("Saved",{timeout:45000})};
const back=async()=>{if(await ctl("‹ All assets").isVisible())await click("‹ All assets")};
const denied=r=>new URL(r.url()).pathname.endsWith("/creator/portable/inspect");
async function exported(name,control){
  const [download]=await Promise.all([studio.waitForEvent("download",{timeout:165000}),click(control)]);
  await download.saveAs(file(name));
  const raw=readFileSync(file(name));
  assert(raw.length>150&&raw.subarray(-136,-128).toString()==="CORESA01"&&raw.subarray(0,2).toString()==="PK");
  report.downloads.push({name,bytes:raw.length,sha256:createHash("sha256").update(raw).digest("hex")});
}
async function full(){
  await back();
  await title("Export ZIP").click();
  await exported("Project.zip","Entire creative project");
}
async function run(control,model,views,count=1){
  const requests=[],jobs=new Map();
  const onResponse=async r=>{
    if(r.url().endsWith("/image/jobs")&&r.request().method()==="POST"){
      const data=r.request().postDataJSON();
      requests.push({id:data.id,model:data.model,status:r.status()});
    }
    if(!r.url().endsWith("/image/queue")||!r.ok())return;
    try{for(const j of (await r.json()).jobs)jobs.set(j.id,j)}catch{}
  };
  studio.on("response",onResponse);
  const started=Date.now();
  try{
    await click(control);
    await expect.poll(()=>requests.length,{timeout:90000}).toBe(count);
    assert(requests.every(q=>q.status===202&&q.model===model));
    const deadline=Date.now()+1000*(model===qwen?1100:600);
    while(Date.now()<deadline){
      const rows=requests.map(q=>jobs.get(q.id));
      if(rows.some(j=>["failed","cancelled"].includes(j?.state))){
        report.failedJob=rows.find(j=>j?.error)?.state;
        throw new Error("Inference failure");
      }
      if(rows.every(j=>j?.state==="complete"&&j.finished)){
        for(const j of rows){
          assert(j.output.width===1024&&j.output.height===1024);
          const refs=j.settings.references?.length||Number(!!j.settings.source);
          assert.equal(refs,views);
          report.operations.push({operation:j.settings.operation,model:j.settings.model,steps:j.settings.steps,views:refs,
            seed:j.settings.seed,seconds:+(j.finished-j.started).toFixed(3),width:j.output.width,height:j.output.height,sha256:j.output.src});
        }
        report.lastBatchSeconds=+( (Date.now()-started)/1000 ).toFixed(3);
        await wait(1600);await save();return;
      }
      await wait(1200);
    }
    throw new Error("Inference timeout");
  }finally{studio.off("response",onResponse)}
}
async function create(){
  log("character studies");
  await input("Project name").fill("Solara campaign");await input("Project name").press("Tab");
  await click("Coresome Assets");await click("Create with AI");
  const categories=await input("Category").locator("option").allTextContents();
  assert.deepEqual(categories,["Character","Property","Interior","Vehicle","Product","Environment"]);
  report.categories=categories;
  await input("Asset name").fill("Ari");
  await input("Brief").fill("Fictional adult fashion editor aged 32, warm brown eyes, short dark curly bob, natural skin texture, small gold hoop earrings, an ivory silk shirt. Front portrait against a muted sage studio wall, soft lateral window light, editorial photography, no text.");
  await run("Generate 4 options",flux,0,4);
  await click("Coresome Assets");await shot("studies");
  await ctl("Approve").first().click();
  await expect(title("References · 1 approved")).toBeVisible();
  await title("Profile and versions").click();
  await input("Version name").fill("Campaign portrait");await click("Save version");
  await save();await shot("approved");
  await exported("Ari.zip","Export Ari ZIP");
  log("reference property");
  await back();await input("Import Coresome Assets").setInputFiles(anchor);
  await input("Asset name").fill("CasaMarea");await input("Category").selectOption("Property");
  await rights();await click("Import references");await ctl("Approve").first().click();
  await title("Add room").click();await input("Room type").selectOption("Kitchen");
  await input("Room description").fill("Travertine floor, warm oak cabinetry and three copper pendants.");
  await click("Save room");await expect(input("Area").locator("option:checked")).toContainText("Kitchen");
  await back();await input("Select Ari").check();await input("Select CasaMarea").check();
  await shot("library");await click("Use 2 in Generate");
  await input("Prompt").fill("@Ari on the sunlit terrace of @CasaMarea. A candid waist-up editorial portrait. Preserve her facial identity, hair and earrings, with the pale villa and pool behind her, natural late afternoon light. One photograph.");
  await rights();
  await expect(screen().getByText(/Detailed edit · 40 steps/)).toBeVisible();
  log("Qwen two approved references");await run("Generate · 1024 × 1024",qwen,2);
  await click("Coresome Assets");await full();
  log("Qwen canvas edit");
  await screen().locator(".thumb").last().click();
  await click("Edit with AI");await input("Describe your change").fill("Replace only her ivory shirt with a deep cobalt silk blouse. Preserve the same face, earrings, pose, perspective and background.");
  await expect(screen().getByText(/Detailed edit · 40 steps/)).toBeVisible();
  await run("Create variation · 1024 × 1024",qwen,1);
  await screen().locator(".thumb").last().click();await save();
  await shot("edited");
  await click("Coresome Assets");await back();
  const d=title("Export ZIP");
  if(!await ctl("Entire creative project").isVisible())await d.click();
  await exported("Campaign.zip","Entire creative project");
}
async function restore(){
  log("check archive");
  await click("Coresome Assets");
  const check=studio.waitForResponse(denied,{timeout:150000});
  await input("Import Coresome Assets").setInputFiles(archive);
  const response=await check;
  if(mode==="isolate"){
    assert([400,403,422].includes(response.status()));
    assert((await response.text()).includes("another account"));
    await expect(ctl("Open restored project")).toHaveCount(0);
    report.archiveDenied=true;
    log("owner protection verified");
    await shot("wrong-owner");
    await click("Generate");await input("Prompt").fill("A cobalt glass bottle in morning window light, minimalist studio still life.");
    await run("Generate · 1024 × 1024",flux,0);
    return;
  }
  assert(response.ok());
  await expect(ctl("Open restored project")).toBeVisible();
  await shot("preview");await rights();await click("Open restored project");
  await expect(input("Project name")).toHaveValue("Solara campaign",{timeout:90000});
  await expect(input("Select Ari")).toBeVisible();await expect(input("Select CasaMarea")).toBeVisible();
  await shot("restored");await full();
  log("continued work");
  await input("Select Ari").check();await click("Use 1 in Generate");
  await input("Prompt").fill("@Ari in warm evening light on a quiet city street, natural candid photograph.");
  await rights();await run("Generate · 1024 × 1024",flux,1);
  await screen().locator(".thumb").last().click();await save();await shot("continued");
}
return {shot,create,restore,input,ctl};
}
