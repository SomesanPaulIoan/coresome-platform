// Editor actions shared by the CPU replay and the physical QA run.
import {expect} from "@playwright/test";
import {createHash} from "node:crypto";
import {readFileSync,writeFileSync,existsSync} from "node:fs";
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
    const deadline=Date.now()+1000*(model===qwen?1100*count:600);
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
          if(!report.type){
            const url=new URL(studio.url());
            url.pathname=url.pathname.replace(/\/$/,"")+"/proxy/api/creator/image/media/"+j.output.src;
            url.search=url.hash="";
            const response=await studio.request.get(url.href,{maxRedirects:0});
            assert(response.ok());
            const data=await response.body();
            assert.equal(createHash("sha256").update(data).digest("hex"),j.output.src);
            writeFileSync(file("frame-"+(report.operations.length+1)+".png"),data);
            await response.dispose();
          }
          report.operations.push({target:j.settings.target?.view||"",references:j.settings.references||[],operation:j.settings.operation,model:j.settings.model,steps:j.settings.steps,views:refs,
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
async function review(key,defaultChoice){
  if(report.type)return defaultChoice;
  log("review "+key);
  const choice=file("review-"+key+".txt");
  await expect.poll(()=>existsSync(choice),{timeout:480000,intervals:[1000,2000]}).toBe(true);
  return readFileSync(choice,"utf8").trim();
}
async function bodyStudies(){
  await rights();
  log("refine approved face");
  await input("Face adjustments").fill("Add a few subtle freckles across her nose and change both earrings to small polished silver hoops. Keep her hairstyle.");
  await run("Refine face",qwen,1);
  await click("Coresome Assets");
  if(await review("face","use")==="use")await click("Use as face");
  log("full body front");
  await input("Build and proportions").fill("Natural athletic build, average height, defined shoulders and balanced proportions. A fitted black crew-neck T-shirt, straight navy jeans and simple white sneakers. Photograph the whole figure in a natural standing pose against a pale grey seamless wall.");
  await run("Create full body",qwen,1);
  await click("Coresome Assets");
  assert.equal(await review("front","use"),"use");
  await click("Approve front");
  const source=report.operations.at(-1).sha256;
  await title("Face and body").click();
  log("full body angles");
  await run("Queue back and both sides",qwen,1,3);
  assert(report.operations.slice(-3).every(o=>o.references[0]===source));
  await click("Coresome Assets");
  const keep=(await review("angles","back,left profile,right profile")).split(",");
  for(const name of ["back","left profile","right profile"])if(keep.includes(name))await click("Approve "+name);
  await save();await shot("body");
  const outfits=["an opaque, sporty navy one-piece swimsuit with a white trim, flat sandals, adult resort lookbook styling","a rust cotton blazer, fitted ivory T-shirt, straight light-blue jeans and clean white sneakers"];
  for(const [index,value] of outfits.entries()){
    log("wardrobe "+(index+1));
    await input("Outfit").fill(value);await run("Try on outfit",qwen,1);
    assert.deepEqual(report.operations.at(-1).references,[source]);await click("Coresome Assets");
  }
  await save();await shot("wardrobe");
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
  const selected=Number(await review("portrait","4"));
  assert(Number.isInteger(selected)&&selected>=1&&selected<=4);
  await ctl("Approve").nth(4-selected).click();
  await expect(title("References · 1 approved")).toBeVisible();
  await title("Profile and versions").click();
  await input("Version name").fill("Campaign portrait");await click("Save version");
  await save();await shot("approved");
  await exported("Portrait.zip","Export Ari ZIP");
  await bodyStudies();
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
  if(anchor&&anchor!=="None"){
    log("single imported portrait");
    await click("Coresome Assets");await back();
    await input("Import Coresome Assets").setInputFiles(anchor);
    await input("Asset name").fill("Mira");await input("Category").selectOption("Character");
    await rights();await click("Import references");
    await expect(ctl("Refine face")).toHaveCount(0);
    await click("Approve");await rights();
    await expect(ctl("Create full body")).toBeVisible();
    await input("Face adjustments").fill("Change the hair to copper auburn, keeping the original haircut, face, eyes, freckles, pose, shirt and gold hoops.");
    await save();await shot("single-portrait");
    await exported("Single.zip","Export Mira ZIP");
    await run("Refine face",qwen,1);
    assert.equal(report.operations.at(-1).target,"Front portrait");
    await click("Coresome Assets");await expect(ctl("Use as face")).toBeVisible();
    await save();await shot("single-result");
    report.importedPortrait=true;
  }
}
return {shot,create,restore,input,ctl};
}
