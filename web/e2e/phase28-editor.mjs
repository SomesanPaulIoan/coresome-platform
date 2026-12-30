import {chromium,firefox,webkit,expect} from "@playwright/test";
import {writeFileSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";
const [, , port,out,source,engine]=process.argv;
const driver=await ({chrome:chromium,firefox,webkit})[engine].launch(engine==="chrome"?{channel:"chrome",args:["--disable-gpu"]}:{});
const page=await driver.newPage({viewport:{width:1440,height:910},acceptDownloads:true});
const errors=[];
page.on("pageerror",error=>errors.push(error.message));
page.on("response",response=>{if(response.status()>=400)errors.push([response.status(),new URL(response.url()).pathname]);});
page.setDefaultTimeout(7500);
const screen=page.locator(".screen");
const ctl=name=>screen.getByRole("button",{name,exact:true});
const click=name=>ctl(name).click();
const input=name=>screen.getByLabel(name,{exact:true});
const check=async name=>{
  await page.screenshot({path:join(out,engine+"-"+name+".png")});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  const a=await page.evaluate(async()=>await window.axe.run(document,{runOnly:{type:"tag",values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}}));
  return a.violations.map(v=>[v.id,v.nodes.slice(0,5).map(n=>n.target)]);
};
try{
  await page.goto("http://127.0.0.1:"+port+"/app/");
  await expect(ctl("Import images")).toBeVisible();
  await page.locator('input[aria-label="Source images"]').setInputFiles(source);
  await expect(ctl("Duplicate")).toBeVisible();
  await click("Background");await click("Select background");
  await expect.poll(()=>page.locator(".plane canvas").nth(2).evaluate(c=>c.getContext("2d").getImageData(0,0,1,1).data[3])).toBeGreaterThan(0);
  await click("Apply as layer cutout");
  await expect(ctl("Remove cutout mask")).toBeVisible();
  await click("Text");await input("Text").fill("É C L A T");await input("Text").press("Tab");
  await input("Color").evaluate(e=>{e.value="#19304f";e.dispatchEvent(new Event("change"));});
  await input("X").fill("50");await input("X").press("Tab");
  await click("Undo");await click("Redo");await click("Save");
  await expect(screen.locator(".save")).toHaveText("Saved");
  await page.reload();await expect(ctl("Layers")).toBeVisible();await click("Layers");
  await expect(input("Text")).toHaveValue("É C L A T");
  await expect(input("X")).toHaveValue("50");
  await page.addScriptTag({path:process.env.AXE_CORE});
  await page.waitForTimeout(500);
  const audits={layers:await check("desktop")};
  await input("Compare").selectOption("Split");await expect(input("Comparison divider")).toBeVisible();
  await input("Compare").selectOption("Side by side");await click("1:1");
  await ctl("100% · Fit").click();
  await click("Switch color theme");
  await click("Enhance");audits.light=await check("compare");
  await input("Compare").selectOption("After");
  await input("AI scale").selectOption("8192");
  await expect(screen.getByText("Output · 8192 × 8192 px · 67.11 MP")).toBeVisible();
  await input("Method").selectOption("Detail");
  await expect(input("Strength")).toHaveValue("100");
  await input("AI scale").selectOption("custom");
  await input("Long edge in pixels").fill("3584");
  await input("Long edge in pixels").press("Tab");
  await expect(screen.getByText("Output · 3584 × 3584 px · 12.85 MP")).toBeVisible();
  await click("Export");
  for(const ext of ["png","jpeg","webp","tiff"]){
    if(ext==="webp"&&!await page.evaluate(()=>document.createElement("canvas").toDataURL("image/webp").startsWith("data:image/webp"))){
      console.log("WebP encode unavailable on "+engine);continue;
    }
    await input("Format").selectOption(ext);
    const [download]=await Promise.all([page.waitForEvent("download"),click("Download image")]);
    await download.saveAs(join(out,engine+"."+ext));
  }
  await click("Assets");await input("Search library").fill("product");
  const [zip]=await Promise.all([page.waitForEvent("download"),click("ZIP all")]);
  await zip.saveAs(join(out,engine+".zip"));
  await click("Generate");
  await input("Model").selectOption("sdxl-base-1.0");
  await input("Quality").selectOption("High Quality");
  await screen.locator("summary").filter({hasText:"Advanced settings"}).click();
  await expect(input("Sampling steps")).toHaveValue("32");
  await input("Model").selectOption("flux2-klein-4b");
  await input("Quality").selectOption("Maximum Quality");
  await expect(ctl("Generate · 2048 × 2048")).toBeVisible();
  await input("Quality").selectOption("Balanced");
  await expect(ctl("Generate · 1024 × 1024")).toBeVisible();
  for(const width of [1024,768,390,320]){
    await page.setViewportSize({width,height:844});await page.waitForTimeout(100);
    assert(await screen.evaluate(e=>e.scrollWidth<=e.clientWidth));
    if(width===390)audits.mobile=await check("mobile");
  }
  await click("Layers");await expect(input("Text")).toHaveValue("É C L A T");
  const report={engine,version:driver.version(),audits,errors};
  writeFileSync(join(out,engine+".json"),JSON.stringify(report,null,2));
  console.log(JSON.stringify(report));
  assert.deepEqual(errors,[]);
  for(const issues of Object.values(audits))assert.deepEqual(issues,[]);
} catch(e){
  console.log(errors);await page.screenshot({path:join(out,engine+"-failure.png")}).catch(()=>{});throw e;
}finally{await driver.close();}
