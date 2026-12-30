import {chromium,firefox,webkit,expect} from "@playwright/test";
import {writeFileSync,readdirSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";
import {inspectCanvas} from "./phase282-checks.mjs";
const [, , port,out,source,engine]=process.argv;
const driver=await ({chrome:chromium,firefox,webkit})[engine].launch(engine==="chrome"?{channel:"chrome",args:["--disable-gpu"]}:{});
const page=await driver.newPage({viewport:{width:1440,height:910},acceptDownloads:true});
const errors=[];
page.on("pageerror",error=>errors.push(error.message));
page.setDefaultTimeout(18000);
const screen=page.locator(".screen");
const ctl=name=>screen.getByRole("button",{name,exact:true});
const click=name=>ctl(name).click();
const input=name=>screen.getByLabel(name,{exact:true});
const idle=async()=>expect(screen.locator(".stage")).toHaveAttribute("aria-busy","false",{timeout:30000});
const save=async()=>{await click("Save");await expect(screen.locator(".save")).toHaveText("Saved",{timeout:30000});};
const shots=name=>page.screenshot({path:join(out,engine+"-"+name+".png")});
const result={engine,version:driver.version(),rows:[],audit:[],errors};
const capture=async (name,trigger)=>{
 const [download]=await Promise.all([page.waitForEvent("download",{timeout:45000}),click(trigger)]);
 await download.saveAs(join(out,engine+"-"+name));
};
const write=()=>writeFileSync(join(out,engine+"-assets.json"),JSON.stringify(result,null,2));
try{
 await page.goto("http://127.0.0.1:"+port+"/app/");
 await expect(ctl("Import images")).toBeVisible();
 await input("Project name").fill("Architecture");
 await input("Prompt").fill("Sunset over the pool");
 await expect(input("Prompt")).toHaveValue("Sunset over the pool");
 const files=readdirSync(source).filter(n=>n.endsWith(".png")).sort().map(f=>join(source,f));
 assert.equal(files.length,20);
 await input("Source images").setInputFiles(files,{timeout:60000});
 await expect(screen.locator(".tile")).toHaveCount(20,{timeout:90000});await idle();
 await page.addScriptTag({path:process.env.AXE_CORE});
 const check=async k=>{
   const a=await page.evaluate(async()=>await window.axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}}));
   result.audit.push({state:k,violations:a.violations.map(v=>[v.id,v.nodes.slice(0,3).map(n=>n.target)])});
 };
 await check("assets");await shots("library");
 // Measure the editor's visible, decoded plane separately from test-driver
 // latency, source re-download, independent decoding and SHA-256 work.
 await screen.locator(".stage").evaluate(stage=>{
   let start;
   window.assetTimes=[];
   stage.getRootNode().addEventListener("click",event=>{
     if(event.target.closest(".tile button,.thumb"))start=performance.now();
   },true);
   new MutationObserver(()=>{
     if(start===undefined||stage.getAttribute("aria-busy")!=="false")return;
     const plane=stage.querySelector(".plane");
     if(plane.hidden||getComputedStyle(plane).visibility==="hidden")return;
     window.assetTimes.push(Math.round((performance.now()-start)*10)/10);
     start=undefined;
   }).observe(stage,{attributes:true,attributeFilter:["aria-busy"]});
 });
 for(let i=0;i<20;i++){
   const start=Date.now(),selector=(i%2?".tile button":".thumb")+" >> nth="+i;
   const row=await inspectCanvas(page,selector);
   assert.equal(await screen.locator(".thumb.on").getAttribute("data-asset"),await screen.locator(".tile button.on").getAttribute("data-asset"));
   assert.equal(await input("Image name").inputValue(),files[19-i].split("/").pop());
   result.rows.push({...row,elapsed_ms:Date.now()-start});write();assert.equal(row.canvas,row.expected);
 }
 assert.equal(new Set(result.rows.map(r=>r.canvas)).size,20);
 result.clickToDecodedPlaneMs=await page.evaluate(()=>window.assetTimes.slice());
 assert.equal(result.clickToDecodedPlaneMs.length,20);
 await screen.locator(".tile input").nth(2).check();await screen.locator(".tile input").nth(7).check();
 const active=await input("Image name").inputValue();
 await capture("selected.zip","ZIP selected");await capture("all.zip","ZIP all");
 assert.equal(await input("Image name").inputValue(),active);
 await screen.locator(".stage").focus();await page.keyboard.press("ArrowRight");await idle();
 await expect(input("Image name")).toHaveValue(files[19].split("/").pop());
 await page.keyboard.press("ArrowLeft");await idle();assert.equal(await input("Image name").inputValue(),active);
 await input("Image name").focus();await page.keyboard.press("ArrowRight");assert.equal(await input("Image name").inputValue(),active);
 await screen.locator(".thumb").nth(1).click();await idle();
 await click("Layers");await click("Text");await input("Text").fill("01 POOL");await input("Text").press("Tab");
 await click("Retouch");await input("Brush").selectOption("Rectangle");
 const r=await screen.locator(".plane").boundingBox();assert(r);
 await page.route("**/image/upload",async request=>{
   await page.waitForTimeout(920);await request.continue();
 },{times:1});
 await page.mouse.move(r.x+r.width*.2,r.y+r.height*.33);await page.mouse.down();
 await page.mouse.move(r.x+r.width*.42,r.y+r.height*.65,{steps:10});await page.mouse.up();
 await screen.locator(".thumb").nth(4).click();
 await expect(screen.locator(".stage")).toHaveAttribute("aria-busy","true");
 await screen.locator(".thumb").nth(6).click();
 await click("Layers");await idle();
 await expect(screen.locator(".thumb").nth(6)).toHaveAttribute("aria-pressed","true");
 assert.equal(await screen.locator(".layer").count(),1);
 result.delayedMask=true;
 await click("Rectangle");await screen.locator(".thumb").nth(1).click();await idle();
 await expect(input("Text")).toHaveValue("01 POOL");
 const mask=()=>screen.locator(".plane canvas").nth(2).evaluate(c=>c.getContext("2d").getImageData(.31*c.width,.45*c.height,1,1).data[3]);
 assert(await mask()>0);
 await click("Undo");await idle();assert.equal(await mask(),0);
 await screen.locator(".thumb").nth(6).click();await idle();await expect(screen.locator(".layer")).toHaveCount(2);
 await screen.locator(".thumb").nth(1).click();await idle();await click("Redo");await idle();
 assert(await mask()>0);await save();await page.reload();await page.addScriptTag({path:process.env.AXE_CORE});await expect(ctl("Layers")).toBeVisible();await idle();
 await click("Layers");await expect(input("Text")).toHaveValue("01 POOL");assert(await mask()>0);
 await screen.locator(".thumb").nth(6).click();await idle();await expect(screen.locator(".layer")).toHaveCount(2);
 await click("Assets");await screen.locator(".thumb").nth(11).click();await idle();
 await click("Export");await capture("active.png","Download image");
 await click("Assets");
 const old=screen.locator(".thumb").nth(4);
 const slow=await old.locator("img").getAttribute("src");
 await page.route("**/media/"+slow.split("/").pop(),async route=>{await page.waitForTimeout(480);await route.continue().catch(()=>{});});
 await old.click();await page.waitForTimeout(50);
 await screen.locator(".history").evaluate(h=>{for(let n=0;n<65;n++)h.children[n%20].click();h.children[9].click()});
 await idle();await page.waitForTimeout(560);
 const read=()=>screen.locator(".plane canvas").nth(1).evaluate(async c=>{
  const data=c.getContext("2d").getImageData(0,0,c.width,c.height).data;
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data))).map(k=>k.toString(16).padStart(2,"0")).join("");
 });
 assert.equal(await read(),result.rows[9].expected);result.rapid=67;
 // Renaming on blur must not detach the thumbnail that is being clicked.
 await click("Clear checks");
 await input("Image name").fill("Marina");
 await screen.locator(".tile button").nth(7).click();await idle();
 assert.equal(await read(),result.rows[7].expected);
 await screen.locator(".thumb").nth(9).click();await idle();
 await expect(input("Image name")).toHaveValue("Marina");
 await input("Collection").fill("Harbor");await input("Collection").press("Tab");
 await click("Favorite");await input("Favorites").check();
 await expect(screen.locator(".tile")).toHaveCount(1);
 await input("Favorites").uncheck();await input("Collection filter").selectOption("Harbor");
 await expect(screen.locator(".tile")).toHaveCount(1);await input("Collection filter").selectOption("");
 await expect(screen.locator(".tile")).toHaveCount(20);
 // Active image deletion must fail closed even with a checked box.
 await screen.locator(".tile input").nth(9).check();await click("Remove checked");
 await expect(screen.locator(".notice")).toContainText("active");await click("Clear checks");
 await input("Source images").setInputFiles(files[10]);await expect(screen.locator(".thumb")).toHaveCount(21);
 await click("Assets");await idle();
 const both=screen.locator(".thumb").filter({has:page.locator('img[src$="'+result.rows[9].src+'"]')});
 await expect(both).toHaveCount(2);
 assert.notEqual(await both.nth(1).getAttribute("data-asset"),await both.first().getAttribute("data-asset"));
 await both.nth(1).click();await idle();await expect(input("Image name")).toHaveValue("Marina");
 await screen.locator(".tile input").first().check();
 page.once("dialog",d=>d.accept());await click("Remove checked");
 await expect(screen.locator(".thumb")).toHaveCount(20);
 assert.equal(await read(),result.rows[9].expected);
 await click("Duplicate");await idle();
 await expect(input("Image name")).toHaveValue("Marina copy");
 await screen.locator(".thumb").nth(10).click();await idle();
 await screen.locator(".tile input").first().check();
 page.once("dialog",d=>d.accept());await click("Remove checked");
 await expect(screen.locator(".thumb")).toHaveCount(20);
 assert.equal(await read(),result.rows[9].expected);result.library=true;
 await click("Edit with AI");await expect(screen.locator(".reference")).toBeVisible();
 await screen.getByText("Explore included models",{exact:true}).click();
 await check("model");
 await shots("edit");await click("Switch color theme");
 for(const width of [1280,1024,820,768,600,390,320]){
   await page.setViewportSize({width,height:844});await page.waitForTimeout(100);
   assert(await screen.evaluate(e=>e.scrollWidth<=e.clientWidth));
   if(width===390){await shots("phone");await check("mobile");}
 }
 await save();assert.deepEqual(errors,[]);
 result.success=true;write();
} catch(e){await shots("error").catch(()=>{});write();throw e;}
finally{await driver.close()}
