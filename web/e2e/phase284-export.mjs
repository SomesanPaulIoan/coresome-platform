import {chromium, firefox, webkit, expect} from "@playwright/test";
import {writeFileSync} from "node:fs";
import {join} from "node:path";
import assert from "node:assert/strict";
const [, , port, out, engine] = process.argv;
const driver = await ({chrome:chromium,firefox,webkit})[engine].launch(engine === "chrome" ?
  {channel:"chrome",args:["--disable-gpu"]} : {});
const viewport = {width:1366,height:900};
const context = await driver.newContext({viewport,acceptDownloads:true,recordVideo:{dir:out,size:viewport}});
const page = await context.newPage(), video = page.video();
const result = {engine, version:driver.version(), downloads:[], axe:[], errors:[], views:[]};
page.on("pageerror", e => result.errors.push(e.message));
const screen = page.locator(".screen"), modal = screen.getByRole("dialog");
const button = name => screen.getByRole("button",{name,exact:true});
const click = name => button(name).click();
const idle = () => expect(screen.locator(".stage")).toHaveAttribute("aria-busy","false",{timeout:30000});
const shot = async name => {
  await page.waitForTimeout(380);
  await page.screenshot({path:join(out,name+".png")});
};
const input = label => modal.getByLabel(label,{exact:true});
const scope = name => modal.getByRole("radio",{name,exact:true}).check();
const open = async () => {
  await idle(); await click("Export"); await expect(modal).toBeVisible();
};
const capture = async (name, trigger) => {
  const [file] = await Promise.all([page.waitForEvent("download",{timeout:150000}),trigger.click()]);
  await file.saveAs(join(out,name));result.downloads.push(name);
};
const audit = async state => {
  const report = await page.evaluate(async () => window.axe.run(document,{runOnly:{type:"tag",
    values:["wcag2a","wcag2aa","wcag21a","wcag21aa"]}}));
  result.axe.push({state,violations:report.violations.map(v => [v.id,v.nodes.slice(0,2).map(n=>n.target)])});
};
const activate = async i => {
  await screen.locator(".thumb").nth(i).click();await idle();
};
const project = async name => {
  await click("Projects");await click(name);await expect(screen.getByLabel("Project name")).toHaveValue(name);
  await idle();
};
const hashCanvas = () => screen.locator(".plane canvas").nth(1).evaluate(async c => {
  const pixels=c.getContext("2d").getImageData(0,0,c.width,c.height).data;
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",pixels))).map(v=>v.toString(16).padStart(2,"0")).join("");
});
const measure = async width => {
  await page.setViewportSize({width,height:width<500?780:840});
  await page.waitForTimeout(120);
  const fit=await modal.evaluate(d=>d.scrollWidth<=d.clientWidth && d.querySelector(".ex-scroll").scrollWidth<=d.clientWidth &&
    d.getBoundingClientRect().bottom<=innerHeight && d.querySelector(".ex-footer").getBoundingClientRect().bottom<=innerHeight);
  result.views.push({width,fit});assert(fit);
};
page.setDefaultTimeout(20000);
try {
  await page.goto("http://127.0.0.1:"+port+"/app/");
  await expect(button("Layers")).toBeVisible(); await idle(); await page.addScriptTag({path:process.env.AXE_CORE});
  await click("Layers");await click("Text");const text=screen.getByLabel("Text",{exact:true});
  await text.fill("SUMMER  /  01");await text.press("Tab");await page.waitForTimeout(600);
  result.canvas=await hashCanvas();await open();await shot("current");await audit("current");
  const active=await screen.locator(".thumb.on").getAttribute("data-asset");
  await page.keyboard.press("ArrowRight");await expect(modal.getByRole("radio",{name:"Selected images"})).toBeChecked();
  await page.keyboard.press("Escape");await expect(modal).toHaveCount(0);await expect(button("Export")).toBeFocused();
  assert.equal(await screen.locator(".thumb.on").getAttribute("data-asset"),active);
  await open();await capture("layered.png",button("Download image"));await open();
  await modal.locator("summary").click();await capture("redownload.png",button("Download again").first());
  await page.keyboard.press("Escape");await activate(2);await click("Switch color theme");
  for (const ext of ["png","jpeg","webp","tiff"]) {
    await open();await input("Format").selectOption(ext);
    if(ext==="webp")await input("Compression").selectOption("small");
    if(ext==="tiff")await input("Compression").selectOption("standard");
    if(ext==="png"){await shot("transparent");await audit("light");}
    await capture("cutout."+ext,button("Download image"));
  }
  await open();await scope("Selected images");await input("Edited").uncheck();await click("Select all");
  await shot("selected");await audit("selected");
  for(const w of [1024,768,600,390,320]){await measure(w);if(w===390){await shot("mobile");await audit("mobile");}}
  await page.setViewportSize(viewport);
  await capture("selected.zip",button("Download ZIP"));
  await open();await scope("All project images");await input("Resolution").selectOption("8k");
  await expect(button("Review enhancement")).toBeDisabled();await shot("resolution-limit");
  await input("Resolution").selectOption("original");await shot("all");
  await capture("collection.zip",button("Download ZIP"));
  await open();await scope("Editable project");await shot("editable");
  await capture("summer.csproject",button("Download project"));
  await click("Projects");await screen.getByLabel("Import signed project").setInputFiles(join(out,"summer.csproject"));
  await click("Import Summer collection · 4 images");await expect(button("Generate").first()).toBeVisible();
  await expect(screen.locator(".inspector h2")).toHaveText("Generate");
  await activate(0);await page.waitForTimeout(300);assert.equal(await hashCanvas(),result.canvas);
  await click("Layers");await shot("recovered");await click("Switch color theme");
  if(engine==="chrome"){
    await activate(1);await open();await scope("Selected images");
    await modal.getByLabel("Include Panorama · Edited").check();await input("Resolution").selectOption("4k");
    await click("Review enhancement");await expect(button("Start enhancement")).toBeVisible();await shot("review");
    await click("Start enhancement");await expect(modal.locator(".ex-message")).toContainText("Enhancing");await shot("processing");
    const file = await page.waitForEvent("download",{timeout:150000});
    await file.saveAs(join(out,"neural.zip"));result.downloads.push("neural.zip");
  }
  await project("Villa masters");
  for(const edge of [4096,8192]){
    await open();await input("Resolution").selectOption(edge===4096?"4k":"8k");
    await shot("master-"+edge);
    await capture("resolve-"+edge+".png",button("Review enhancement"));
  }
  await activate(0);await open();await capture("inspected.png",button("Download image"));
  await project("Color studies");
  for(const n of [1,10,50,100]){
    await open();await scope(n===100?"All project images":"Selected images");
    if(n<100)await modal.locator(".ex-gallery").evaluate((g,n)=>{
      for(const check of [...g.querySelectorAll("input")].slice(0,n))check.click();
    },n);
    await expect(modal.locator(".ex-controls strong")).toContainText(n+" image");
    if(n===100)await shot("hundred");
    await capture("batch-"+n+".zip",button("Download ZIP"));
  }
  await open();await scope("All project images");await input("Format").selectOption("tiff");
  const started=page.waitForResponse(r=>r.url().endsWith("/exports/start"));
  await click("Download ZIP");await started;await click("Cancel export");
  await expect(modal.locator(".ex-message")).toContainText("cancelled");
  await shot("cancelled");
  await capture("retry.zip",button("Retry export"));
  await page.waitForTimeout(550);
} catch(e){await shot("failure").catch(()=>{});throw e;}
finally{
  writeFileSync(join(out,"browser.json"),JSON.stringify(result,null,2));
  await context.close();await video.saveAs(join(out,"export.webm"));await driver.close();
}
