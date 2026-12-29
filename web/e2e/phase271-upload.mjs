// Local only. The fresh project contains no generated clips.
import {chromium,firefox,webkit,expect} from "@playwright/test";
import assert from "node:assert/strict";
import {readFileSync,writeFileSync} from "node:fs";
import {join} from "node:path";
const [port,out,source,engine]=process.argv.slice(2);
assert(/^\d+$/.test(port));
const combined=process.env.STUDIO_TEST_UHD==="1";
const targetRate=combined?60:30;
const browser=await ({chrome:chromium,firefox,webkit})[engine].launch(engine==="chrome"?{channel:"chrome",args:["--disable-gpu"]}:{});
const context=await browser.newContext({viewport:{width:1440,height:960},acceptDownloads:true,
  ...(engine==="chrome"?{recordVideo:{dir:out,size:{width:1200,height:800}}}:{})});
const page=await context.newPage(), origin="http://127.0.0.1:"+port+"/app/";
const errors=[],checks=[];
page.on("pageerror",error=>errors.push(error.name));
const button=(root,name)=>root.getByRole("button",{name,exact:true});
const shot=async label=>{await page.waitForTimeout(300);await page.screenshot({path:join(out,label+".png")});};
const dialog=page.locator(".cut-export"),modal=page.locator(".compare-video"),library=page.locator(".cut-left");
const media=()=>button(page.locator(".cut-nav"),"Media").click();
async function inspect(target,label){
  for(const [width,height] of [[1440,960],[820,1050],[390,844]]){
    await page.setViewportSize({width,height});await shot(label+width);
    assert(await target.evaluate(e=>e.scrollWidth-e.clientWidth<2));
    assert.equal(await target.locator("button:visible").evaluateAll(els=>els.filter(e=>!e.innerText&&!e.ariaLabel).length),0);
    if(process.env.AXE_SOURCE&&width===1440){
      await page.evaluate(readFileSync(process.env.AXE_SOURCE,"utf8"));
      const problems=await target.evaluate(async el=>(await window.axe.run(el)).violations.map(v=>[v.id,v.impact,v.nodes.map(n=>n.target)]));
      checks.push({width,label,problems});
    }
  }
  await page.setViewportSize({width:1440,height:960});
}
try{
  await page.goto(origin);
  await media();
  await shot("upload");
  await library.locator('input[type="file"][accept*=".mov"]').setInputFiles(source);
  const enhance=button(library,"Enhance clip").first();
  await expect(enhance).toBeVisible({timeout:30000});
  await shot("imported");
  await enhance.click();
  if(combined){
    await dialog.getByLabel("AI Super Resolution").check();
    await dialog.getByRole("combobox",{name:"Resolution",exact:true}).selectOption("2160");
  } else await dialog.getByLabel("AI Super Resolution").uncheck();
  await dialog.getByRole("combobox",{name:"Frame rate",exact:true}).selectOption(String(targetRate));
  await dialog.locator("summary").click();
  await expect(dialog).toContainText("Small moving objects can blur or shift.");
  await dialog.getByLabel("Preview start (s)").fill("1000");
  await expect(button(dialog,"Preview 2 s")).toBeDisabled();
  await expect(dialog).toContainText("Choose a preview start inside the clip.");
  await dialog.getByLabel("Preview start (s)").fill("0.5");
  await expect(dialog).toContainText("Sample · 2.00 s");
  await expect(button(dialog,"Preview 2 s")).toBeEnabled();
  await inspect(dialog,"settings");
  const submit=async name=>{
    const event=page.waitForResponse(r=>r.url().endsWith("/projects/export-timeline"));
    await button(dialog,name).click();
    const response=await event;
    assert(response.ok());
    const job=await response.json();
    for(let i=0;i<(combined?720:150);i++){
      const r=await (await page.request.get(origin+"proxy/api/creator/jobs/"+job.id)).json();
      if(r.state==="failed")throw new Error(r.error);
      if(r.output)return r.output;
      await page.waitForTimeout(500);
    }
    throw new Error("Missing processed media");
  };
  const sample=await submit("Preview 2 s");
  assert(sample.enhancement.preview_start>0&&sample.frames===targetRate*2&&sample.enhancement.metrics.intermediate_frames>0);
  await media();
  await button(library,"Compare sample").first().click();
  await expect.poll(()=>modal.locator("video").evaluateAll(v=>v.filter(x=>x.readyState>=2).length),{timeout:15000}).toBe(2);
  await modal.getByRole("combobox",{name:"View",exact:true}).selectOption("split");
  const area=await modal.locator(".compare-viewport").last().boundingBox();
  await page.mouse.move(area.x+area.width*.5,area.y+area.height*.5);await page.mouse.down();
  await page.mouse.move(area.x+area.width*.72,area.y+area.height*.5,{steps:10});await page.mouse.up();
  assert(Math.abs(Number(await modal.getByLabel("Split position").inputValue())-72)<=1);
  await button(modal,"Next frame").click();
  await expect(modal.getByLabel("Output frame")).toHaveValue("1");
  await expect.poll(()=>modal.locator("video").first().evaluate(v=>v.currentTime)).toBeGreaterThan(.5);
  await inspect(modal,"comparison");
  await button(modal,"Play").click();
  await expect(button(modal,"Play")).toBeVisible({timeout:9000});
  await button(modal,"Close").click();
  await enhance.click();
  if(combined){
    await dialog.getByLabel("AI Super Resolution").check();
    await dialog.getByRole("combobox",{name:"Resolution",exact:true}).selectOption("2160");
  } else await dialog.getByLabel("AI Super Resolution").uncheck();
  await dialog.getByRole("combobox",{name:"Frame rate",exact:true}).selectOption(String(targetRate));
  const entire=await submit("Enhance clip");
  assert.equal(entire.fps,targetRate);
  if(combined)assert(entire.width===3840&&entire.height===2160&&entire.enhancement.metrics.upscaled_frames>0);
  assert(!entire.enhancement.preview&&entire.enhancement.metrics.intermediate_frames>0);
  await media();await button(library,"Compare").first().click({timeout:15000});
  const file=page.waitForEvent("download");
  await modal.getByRole("link").click();await (await file).saveAs(join(out,"result.mp4"));
  assert.equal(readFileSync(join(out,"result.mp4")).length,entire.bytes);
  await modal.locator("summary").click();
  const reportDownload=page.waitForEvent("download");
  await button(modal,"Save processing report").click();
  await (await reportDownload).saveAs(join(out,"delivery.json"));
  const report=JSON.parse(readFileSync(join(out,"delivery.json")));
  assert.equal(report.output.sha256,entire.sha256);
  assert.equal(report.layer_samples.intermediate_frames,entire.enhancement.metrics.intermediate_frames);
  assert(!("original" in report));
  assert.deepEqual(errors,[]);
  writeFileSync(join(out,"verified.json"),JSON.stringify({production:false,engine,version:browser.version(),
    frames:entire.frames,intermediate:entire.enhancement.metrics.intermediate_frames,checks,errors},null,2));
} catch(e) {await shot("failure");throw e;}
finally {await context.close();await browser.close();}
