// Isolated Studio on loopback. Screenshots are never production evidence.
import {chromium,expect} from "@playwright/test";
import assert from "node:assert/strict";
import {join} from "node:path";
import {writeFileSync} from "node:fs";
const [port,out]=process.argv.slice(2);
assert(/^\d+$/.test(port));
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const context=await browser.newContext({viewport:{width:1440,height:1000},acceptDownloads:true,
  recordVideo:{dir:out,size:{width:1280,height:888}}});
const page=await context.newPage(), origin="http://127.0.0.1:"+port+"/app/";
const errors=[];
page.on("pageerror",error=>errors.push(error.message));
const button=(root,name)=>root.getByRole("button",{name,exact:true});
const dialog=page.locator(".cut-export");
const nav=page.locator(".cut-nav"), left=page.locator(".cut-left");
const shot=async label=>{await page.waitForTimeout(250);await page.screenshot({path:join(out,label+".png")});};
const read=async path=>(await page.request.get(origin+"proxy/api/creator/"+path)).json();
const save=()=>expect(page.locator("#creator-save-state")).toHaveText("Saved",{timeout:15000});
const combo=name=>dialog.getByRole("combobox",{name,exact:true});
const layouts=[];
try{
  await page.goto(origin);
  await button(nav,"Media").click();
  await button(left,"Add to timeline").first().click();await save();
  const project=(await read("queue")).projects[0];
  const edit=async()=>(await read("projects/"+project.id)).timeline.clips[0].asset;
  const original=await edit();
  await button(page,"Export MP4").click();
  await combo("Resolution").selectOption("2160");
  await combo("Frame rate").selectOption("60");
  await expect(button(dialog,"Queue MP4")).toBeDisabled();
  await dialog.getByLabel("AI Super Resolution").check();
  await dialog.getByLabel("AI Frame Interpolation").check();
  await expect(button(dialog,"Queue MP4")).toBeEnabled();
  for(const [width,height,theme] of [[1440,1000,"dark"],[820,1040,"light"],[390,844,"dark"],[390,844,"light"]]){
    await page.setViewportSize({width,height});
    await page.evaluate(t=>{document.documentElement.dataset.theme=t;document.documentElement.style.colorScheme=t;},theme);
    await shot("export-"+width+"-"+theme);
    const size=await dialog.evaluate(e=>[e.scrollWidth,e.clientWidth]);
    assert(size[0]<=size[1]+1);layouts.push({width,height,theme});
  }
  await button(dialog,"Cancel").click();
  await page.setViewportSize({width:1440,height:1000});
  await button(page.locator(".cut-inspector"),"Enhance clip").click();
  await combo("Resolution").selectOption("2160");
  await shot("enhance-clip");
  const sent=page.waitForResponse(r=>r.url().endsWith("/projects/export-timeline"));
  await button(dialog,"Enhance clip").click();
  const response=await sent;assert(response.ok(),String(response.status()));
  const queued=await response.json();
  await page.reload();await button(nav,"Queue").click();
  await expect(page.locator(".creator-queue")).toContainText("Ridge excerpt",{timeout:15000});
  let result;
  for(let n=0;n<240;n++){
    result=await read("jobs/"+queued.id);
    if(result.state==="failed")throw Error(result.error);
    if(result.progress?.step&&!layouts.some(x=>x.progress)){
      await shot("progress");layouts.push({progress:result.progress.step});
    }
    if(result.output)break;
    await page.waitForTimeout(1000);
  }
  assert(result?.output?.enhancement?.metrics.intermediate_frames>0);
  assert(result.output.enhancement.metrics.upscaled_frames>0);
  assert.equal(result.output.frames,19);assert.equal(result.output.fps,60);
  assert.equal(result.output.width,3840);assert.equal(result.output.height,2160);
  assert.equal(await edit(),original);
  await button(nav,"Media").click();
  await button(left,"Compare").first().click();
  const modal=page.locator(".compare-video");
  await expect.poll(()=>modal.locator("video").evaluateAll(v=>v.filter(x=>x.readyState>=2).length)).toBe(2);
  await button(modal,"Next frame").click();
  await expect(modal.getByLabel("Output frame")).toHaveValue("1");
  await modal.getByLabel("Detail").selectOption("2");
  await shot("compare");
  await modal.getByRole("combobox",{name:"View",exact:true}).selectOption("split");
  await modal.getByLabel("Split position").fill("38");
  await expect(modal.locator(".compare-split")).toBeVisible();
  const bounds=await modal.locator(".compare-viewport").last().boundingBox();
  await page.mouse.move(bounds.x+bounds.width*.68,bounds.y+bounds.height*.4);
  const centers=await modal.locator("video").evaluateAll(els=>els.map(e=>e.style.transformOrigin));
  assert.equal(centers[0],centers[1]);assert.notEqual(centers[0],"50% 50%");
  await shot("split");
  await page.setViewportSize({width:390,height:844});
  await expect.poll(()=>modal.evaluate(e=>e.scrollWidth-e.clientWidth)).toBeLessThan(2);
  await shot("split-mobile");
  await page.setViewportSize({width:1440,height:1000});
  await modal.getByRole("combobox",{name:"View",exact:true}).selectOption("pair");
  await button(modal,"Previous frame").click();await button(modal,"Play").click();
  await expect(button(modal,"Play")).toBeVisible({timeout:5000});
  const file=page.waitForEvent("download");
  await modal.getByRole("link").click();await (await file).saveAs(join(out,"excerpt.mp4"));
  await button(modal,"Close").click();
  await button(left,"Use enhanced clip").first().click();await save();
  await expect.poll(edit).toBe(result.id);
  await button(page,"Undo").click();await expect.poll(edit).toBe(original);
  await button(page,"Redo").click();await expect.poll(edit).toBe(result.id);
  await button(page.locator(".cut-inspector"),"Restore original").click();await expect.poll(edit).toBe(original);
  assert.deepEqual(errors,[]);
  writeFileSync(join(out,"acceptance.json"),JSON.stringify({production:false,engine:browser.version(),layouts,
    output:{...result.output,enhancement:{...result.output.enhancement,original:undefined},url:undefined,filename:undefined},
    refresh:true,download:true,replace:true,undo:true,redo:true,restore:true},null,2));
} catch(error){await shot("failure");console.error(errors);throw error;}
finally {await context.close();await browser.close();}
