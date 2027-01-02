import {chromium,firefox,webkit,expect} from "@playwright/test";
import {join} from "node:path";
import {writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const [, , port,out,src,engine,templates]=process.argv;
const driver=await ({chrome:chromium,firefox,webkit})[engine].launch(engine==="chrome"?{channel:"chrome",args:["--disable-gpu"]}:{});
const viewport={width:1410,height:912};
const context=await driver.newContext({viewport,acceptDownloads:true,recordVideo:{dir:out,size:viewport}});
const page=await context.newPage(),video=page.video(),errors=[];
page.on("pageerror",e=>{errors.push(e.message);console.log("error",e.message);});
const screen=page.locator(".screen");
const ctl=name=>screen.getByRole("button",{name,exact:true});
const click=name=>ctl(name).click();
const input=name=>screen.getByLabel(name,{exact:true});
const shot=async n=>{await page.waitForTimeout(380);await page.screenshot({path:join(out,n+".png")});};
const back=()=>click("‹ All assets");
const rights=()=>screen.getByLabel(/I have the rights/).first().check();
const upload=async(...names)=>input("Import Coresome Assets").setInputFiles(names.map(n=>join(src,n+".png")));
page.setDefaultTimeout(11000);
try {
  const endpoint="**/app/proxy/api/meta";
  let loaded=false;
  page.on("request",r=>{if(r.url().endsWith("/coresome-assets.js"))loaded=true;});
  await page.route(endpoint,async route=>{
    const response=await route.fetch(),json=await response.json();
    json.image_studio.features=json.image_studio.features.filter(f=>!["creative","qwen-edit"].includes(f));
    json.models=json.models.filter(m=>!m.id.includes("2511"));
    await route.fulfill({response,json});
  });
  await page.goto("http://127.0.0.1:"+port+"/app/");
  await expect(ctl("Assets")).toBeVisible();
  await expect(ctl("Coresome Assets")).toHaveCount(0);assert(!loaded);
  await click("Assets");await shot("essential");
  await page.unroute(endpoint);
  // Only for routing assertions. The fixture accepts validation requests and cannot run inference.
  await page.route(endpoint,async route=>{
    const response=await route.fetch(),json=await response.json();
    for(const m of json.models)m.state="ready";
    await route.fulfill({response,json});
  });
  await page.reload();
  await click("Coresome Assets");await click("Create with AI");
  await input("Asset name").fill("Mira");await input("Brief").fill("Warm amber eyes, short black bob and gold hoops.");
  await shot("create");await back();
  await upload("mira0","mira2");await input("Asset name").fill("Mira");await rights();
  await click("Import references");
  await screen.getByText("Label Reference 1",{exact:true}).click();
  await input("Suggested view").first().selectOption("Front portrait");
  await ctl("Save label").first().click();
  await expect(screen.getByText("Label Front portrait",{exact:true})).toBeVisible();
  await ctl("Approve").first().click();
  await shot("portrait");
  await screen.getByText("Reference sheet",{exact:true}).click();
  const sheetRequests=[];
  const onSheet=r=>{if(r.url().endsWith("/image/jobs"))sheetRequests.push(r.postDataJSON());};
  page.on("request",onSheet);
  await click("Queue 4 views");await expect(ctl("Queue 4 views")).toBeEnabled();
  page.off("request",onSheet);
  assert.deepEqual(sheetRequests.map(r=>r.target.view),["Front portrait","Left profile","Right profile","45 degree portrait"]);
  for(const r of sheetRequests){
    assert.equal(r.model,"qwen-image-edit-2511-fp8mixed");
    assert.ok(r.prompt.includes(r.target.view));
    assert.deepEqual(r.bindings,sheetRequests[0].bindings);
    assert.deepEqual(r.revision,sheetRequests[0].revision);
  }
  await shot("sheet");await screen.getByText("Reference sheet",{exact:true}).click();
  await screen.getByText("Profile and versions",{exact:true}).click();
  await input("Version name").fill("Studio");await click("Save version");
  await screen.getByText("Profile and versions",{exact:true}).click();await screen.locator(".inspector").getByRole("button",{name:"Undo",exact:true}).click();
  await screen.getByText("Profile and versions",{exact:true}).click();await screen.locator(".inspector").getByRole("button",{name:"Redo",exact:true}).click();
  const history=()=>screen.getByText("Profile and versions",{exact:true}).click();
  const step=name=>screen.locator(".inspector").getByRole("button",{name,exact:true}).click();
  await history();await input("Restore version").selectOption("2");
  await screen.getByText(/References · 1 approved/).click();
  await screen.getByText("Label Front portrait",{exact:true}).click();await click("Make primary");
  await expect(screen.getByText("Primary · Front portrait",{exact:true})).toBeVisible();
  await history();await expect(input("Restore version")).toHaveValue("4");await step("Undo");
  await history();await expect(input("Restore version")).toHaveValue("2");await step("Redo");
  await history();await expect(input("Restore version")).toHaveValue("4");
  await input("Variant name").fill("MiraStudio");await click("Duplicate");
  await expect(screen.getByText("@MiraStudio",{exact:true})).toBeVisible();
  await back();await upload("casa1");await input("Asset name").fill("CasaMarea");await input("Category").selectOption("Property");await rights();
  await click("Import references");await click("Approve");
  await screen.getByText("Add room",{exact:true}).click();await input("Room type").selectOption("Kitchen");
  await input("Room description").fill("Oak cabinets and three copper pendants over a travertine island.");
  await click("Save room");await expect(input("Area").locator("option:checked")).toContainText("Kitchen");
  await shot("room");await back();
  await input("Select Mira").check();await input("Select CasaMarea").check();
  await shot("library");await click("Use 2 in Generate");await expect(input("Prompt")).toHaveValue("@Mira and @CasaMarea ");
  const verify=async(prompt,model)=>{
    await input("Prompt").fill(prompt);
    await expect(screen.getByText(model.includes("2511")?/Detailed edit · 40 steps/:/Fast edit · 4 steps/)).toBeVisible();
    await expect(screen.getByText(/Allow several minutes per image/)).toHaveCount(model.includes("2511")?1:0);
    const [req]=await Promise.all([page.waitForResponse(r=>r.url().endsWith("/image/jobs")),click("Generate · 1024 × 1024")]);
    assert(req.ok());assert.equal(req.request().postDataJSON().model,model);
    await expect(ctl("Generate · 1024 × 1024")).toBeEnabled();
  };
  await verify("@Mira on the terrace of @CasaMarea","qwen-image-edit-2511-fp8mixed");
  await verify("@Mira with warmer lighting","flux2-klein-4b");
  await screen.getByText("Advanced",{exact:true}).click();
  await input("Pipeline").selectOption("flux2-klein-4b");
  await verify("@Mira inside @CasaMarea","flux2-klein-4b");
  await click("Coresome Assets");await click("Switch color theme");await shot("light");
  await page.setViewportSize({width:390,height:844});await shot("mobile");
  assert(await screen.evaluate(e=>e.scrollWidth<=e.clientWidth));
  await page.setViewportSize(viewport);
  const [file]=await Promise.all([page.waitForEvent("download"),click("Export selected")]);
  const transfer=join(out,"Vară · personal.ZIP");
  await file.saveAs(transfer);
  const offsets=[],uploads=new Set();
  let interrupted=false;
  const intercept=async route=>{
    const req=route.request(),url=new URL(req.url());
    if(req.method()!=="PUT")return route.continue();
    assert.match(url.searchParams.get("name"),/^Assets-[a-f0-9]{64}\.zip$/);
    uploads.add(url.pathname);offsets.push(Number(url.searchParams.get("offset")));
    if(!interrupted&&offsets.at(-1)>0){
      interrupted=true;
      return route.fulfill({status:503,json:{message:"Connection interrupted"}});
    }
    return route.continue();
  };
  await page.route("**/app/files/uploads/**",intercept);
  await input("Import Coresome Assets").setInputFiles(transfer);
  await expect(screen.getByText("Connection interrupted",{exact:true})).toBeVisible();
  await expect(ctl("Open restored project")).toHaveCount(0);
  await input("Import Coresome Assets").setInputFiles(transfer);
  await expect(ctl("Open restored project")).toBeVisible({timeout:20000});await shot("preview");await rights();
  await page.unroute("**/app/files/uploads/**",intercept);
  assert.equal(uploads.size,1);assert.deepEqual(offsets.slice(0,3),[0,1048576,1048576]);
  await click("Open restored project");await expect(input("Project name")).toHaveValue("Coresome Assets");
  await expect(input("Select Mira")).toBeVisible();await shot("restored");
  await input("Import Coresome Assets").setInputFiles(transfer);
  await expect(ctl("Add profiles to this project")).toBeVisible({timeout:20000});await rights();
  await click("Add profiles to this project");await expect(input("Select Mira-2")).toBeVisible({timeout:20000});
  await expect(input("Select CasaMarea-2")).toBeVisible();
  await shot("merged");
  await click("Create with AI");await input("Asset name").fill("Alba");
  await screen.getByText("Define details",{exact:true}).click();
  await input("Adult age").fill("33");await click("Eyes · Amber");
  await input("Hair").fill("wavy bob");await click("Hair · Blonde");await click("Hair · Copper");
  await expect(input("Hair")).toHaveValue("Copper, wavy bob");
  await expect(ctl("Hair · Copper")).toHaveAttribute("aria-pressed","true");
  await ctl("Hair · Copper").scrollIntoViewIfNeeded();await shot("details");
  const first=[];
  const onDraft=r=>{if(r.url().endsWith("/image/jobs"))first.push(r.postDataJSON());};
  page.on("request",onDraft);
  await click("Generate 4 options");
  await expect.poll(()=>first.length).toBe(4);
  page.off("request",onDraft);
  assert.equal(new Set(first.map(r=>r.seed)).size,4);
  for(const req of first){
    assert.match(req.prompt,/fictional adult/);assert.match(req.prompt,/Eyes Amber/);assert.match(req.prompt,/Hair Copper, wavy bob/);
    assert.equal(req.model,"flux2-klein-4b");
    assert.deepEqual(req.bindings,[]);assert.equal(req.target.view,"First study");
  }
  await back();
  await upload("mira3");
  await input("Asset name").fill("Lia");await rights();await click("Import references");
  await expect(ctl("Refine face")).toHaveCount(0);
  await click("Approve");await expect(ctl("Create full body")).toBeVisible();
  await input("Face adjustments").fill("Add light freckles.");
  const [face]=await Promise.all([page.waitForResponse(r=>r.url().endsWith("/image/jobs")),click("Refine face")]);
  assert(face.ok());
  await expect(ctl("Refine face")).toBeEnabled();
  await input("Build and proportions").fill("Athletic adult, neutral standing pose.");
  const [body]=await Promise.all([page.waitForResponse(r=>r.url().endsWith("/image/jobs")),click("Create full body")]);
  assert(body.ok());await expect(ctl("Create full body")).toBeEnabled();
  const a=face.request().postDataJSON(),b=body.request().postDataJSON();
  assert.equal(a.target.view,"Front portrait");assert.equal(b.target.view,"Full body · front");
  assert.equal(a.model,"qwen-image-edit-2511-fp8mixed");assert.equal(b.model,a.model);
  assert.equal(a.bindings[0].refs.length,1);assert.deepEqual(a.bindings,b.bindings);
  await shot("one-portrait");await back();
  if(templates){
    for(const name of ["Mira","CasaMarea"]){
      await input("Import Coresome Assets").setInputFiles(join(templates,name+".zip"));
      await expect(ctl("Open restored project")).toBeVisible({timeout:40000});
      await expect(screen.getByText(/Coresome sample/)).toBeVisible();
      await rights();await click("Open restored project");
      await expect(input("Project name")).toHaveValue(name==="Mira"?"Mira · Editorial":"CasaMarea",{timeout:30000});
      await expect(input("Select "+name)).toBeVisible();
      await shot("example-"+name);
    }
  }
  assert.deepEqual(errors,[]);
  writeFileSync(join(out,"browser.json"),JSON.stringify({engine,version:driver.version(),errors,templates:!!templates,essential:true,restored:true,merged:true,branchedUndo:true,primary:true,onePortrait:true,duplicate:true,resumeOffsets:offsets,guidedDrafts:first.length},null,2));
} catch(e){
  await shot("failure");console.log(await screen.locator(".notice").textContent({timeout:1000}).catch(()=>""));throw e;
}finally{await context.close();await video.saveAs(join(out,"walkthrough.webm"));await driver.close();}
