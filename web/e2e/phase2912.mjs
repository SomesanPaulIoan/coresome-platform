import {chromium, firefox, webkit, expect} from "@playwright/test";
import {join} from "node:path";
import {writeFileSync} from "node:fs";
import assert from "node:assert/strict";

const [port,dir,engine,w,id]=process.argv.slice(2);
const width=Number(w), height=width<800?844:960, mobile=width<800;
const root="http://127.0.0.1:"+port+"/app/";
const browser=engine==="chrome"?await chromium.launch({channel:"chrome",args:["--disable-gpu"]}):
  await ({firefox,webkit})[engine].launch({executablePath:process.env.STUDIO_BROWSER_PATH});
const context=await browser.newContext({viewport:{width,height},recordVideo:{dir,size:{width,height}}});
const page=await context.newPage(), errors=[];
page.on("pageerror",e=>errors.push(e.message));
page.setDefaultTimeout(15000);
const room=page.locator(".cut"), button=(name,area=room)=>area.getByRole("button",{name,exact:true}).first();
const tool=async name=>mobile?page.getByLabel("Editing tool").selectOption({label:name}):
  button(name,page.locator(".cut-nav")).click();
const snap=async name=>{
  await page.waitForTimeout(300);
  await page.screenshot({path:join(dir,name+".png"),fullPage:true,animations:"disabled"});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth)<=width);
};
try {
  await page.addInitScript(({id,mobile})=>{
    sessionStorage.setItem("creator:/app:project",id);
    localStorage.setItem("coresome-theme-preference",mobile?"light":"dark");
  },{id,mobile});
  await page.goto(root);await room.waitFor();
  await tool("Assets");
  await button("Add to timeline",room.locator(".cut-asset").filter({hasText:"Coast.mp4"})).click();
  await tool("Edit with AI");
  await button("Edit a moving region").click();
  const dlg=page.getByRole("dialog",{name:"Edit a moving region"});
  const canvas=dlg.locator("canvas");
  await expect(dlg.getByRole("status")).toContainText("Review the new take");
  await dlg.getByLabel("Edit until (seconds)").fill("3");
  await dlg.getByLabel("What should change?").fill("Make the swimsuit violet");
  await expect(dlg.getByRole("status")).toContainText("Review the new take");
  const box=await canvas.boundingBox();
  await page.mouse.move(box.x+.44*box.width,box.y+.265*box.height);await page.mouse.down();
  await page.mouse.move(box.x+.56*box.width,box.y+.586*box.height,{steps:10});await page.mouse.up();
  await canvas.focus();await canvas.press("ArrowRight");await canvas.press("ArrowLeft");
  await button("Refine outline",dlg).click();
  for(const [x,y] of [[.47,.307],[.487,.323],[.505,.325],[.53,.306],[.541,.34],[.535,.43],
      [.541,.48],[.52,.51],[.5,.549],[.48,.505],[.457,.473],[.464,.42],[.46,.34]]){
    const r=await canvas.boundingBox();
    await page.mouse.click(r.x+x*r.width,r.y+y*r.height);
  }
  await dlg.locator("summary").filter({hasText:"Mask and limitations"}).click();
  await dlg.getByLabel("Colour tolerance").fill("63");
  await dlg.locator("summary").filter({hasText:"Mask and limitations"}).click();
  await snap("selection");
  const response=page.waitForResponse(r=>r.url().endsWith("/projects/local-edit"));
  await button("Create a separate take",dlg).click();
  const res=await response;assert.equal(res.status(),202,(await res.text()).slice(0,200));
  const take=await res.json();
  await expect(room.getByLabel("Take from Assets")).toHaveValue(take.id,{timeout:35000});
  await button("Compare source and take").click();
  const review=page.getByRole("dialog",{name:"Compare versions"});
  await expect(review.getByLabel("Output frame")).toHaveAttribute("max","71");
  await button("Play",review).click();await page.waitForTimeout(1100);await snap("compare");
  await button("Close",review).click();
  await button("Replace range").click();
  const pieces=async()=> (await (await page.request.get(root+"proxy/api/creator/projects/"+id)).json()).timeline.clips.filter(c=>c.track==="video");
  await expect.poll(async()=> (await pieces()).map(c=>c.duration)).toEqual([72,48]);
  await button("Undo").click();await expect.poll(async()=> (await pieces()).length).toBe(1);
  await button("Redo").click();await expect.poll(async()=> (await pieces()).length).toBe(2);
  await page.reload();await room.waitFor();await tool("Edit with AI");
  await expect.poll(async()=> (await pieces())[0].asset).toBe(take.id);
  await snap("restored");
  await tool("Audio");
  await room.getByLabel("Start from a style").selectOption("Tropical house");
  await expect(room.getByLabel("Music prompt")).toHaveValue("");
  await button("Apply style").click();
  await expect(room.getByLabel("Music prompt")).toHaveValue(/Syncopated mallets/);
  await expect(room.getByLabel("Tempo · BPM")).toHaveValue("112");
  await room.locator("summary").filter({hasText:"Cut to a beat"}).click();
  await room.getByLabel("Beat guide · BPM").fill("120");
  await button("Set downbeat at playhead").click();
  await expect(room.locator(".cut-ruler .downbeat").first()).toBeAttached();
  await button("Next beat").click();
  await snap("beat");
  await button("Previous beat").click();
  await button("Export MP4").click();
  const delivery=page.getByRole("dialog",{name:"Export timeline"});
  await delivery.locator("summary").filter({hasText:"Project files"}).click();
  await button("Project media ZIP",delivery).click();
  await expect(delivery.getByRole("link",{name:/Download ZIP/})).toHaveAttribute("download",/^media-[a-f0-9]{64}\.zip$/);
  await snap("package");
  await button("Editable project",delivery).click();
  await expect(delivery.getByRole("link",{name:/Download project/})).toHaveAttribute("download",/^project-[a-f0-9]{64}\.csproject$/);
  assert.deepEqual(errors,[]);
  writeFileSync(join(dir,"browser.json"),JSON.stringify({engine,width,build:browser.version(),
    theme:mobile?"light":"dark",range:[0,72],restored:true,undo:true,redo:true,zip:true,editable:true,beatGuide:true,errors},null,2)+"\n");
} catch(e) {
  console.error(errors);await page.screenshot({path:join(dir,"diagnostic.png"),fullPage:true});throw e;
} finally {
  await context.close();await page.video().saveAs(join(dir,"session.webm"));await browser.close();
}
