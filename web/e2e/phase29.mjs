import {chromium,expect} from "@playwright/test";
import {join} from "node:path";
const [, ,port,dir,mode]=process.argv;
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const errors=[];
try {
  for (const [width,theme] of [[1440,"dark"],[390,"light"]]){
    const context=await browser.newContext({viewport:{width,height:width===390?844:940},
      ...(mode!=="before"&&width===1440?{recordVideo:{dir,size:{width,height:940}}}:{})});
    const page=await context.newPage();
    const recording=page.video();
    page.setDefaultTimeout(7500);
    page.on("pageerror",error=>{console.error(error.message);errors.push(error.message);});
    await page.addInitScript(t=>localStorage.setItem("coresome-theme-preference",t),theme);
    await page.goto("http://127.0.0.1:"+port+"/app/");
    const room=page.locator(".cut");
    const btn=(name,root=room)=>root.getByRole("button",{name,exact:true}).first();
    const tool=async (name)=>width>800?btn(name,page.locator(".cut-nav")).click():
      page.getByLabel("Editing tool").selectOption({label:name});
    const snap=async label=>{
      await page.waitForTimeout(420);
      await page.screenshot({path:join(dir,[mode,width,theme,label].join("-")+".png"),animations:"disabled",fullPage:true});
      expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    };
    await room.waitFor();
    await page.getByLabel("Project name",{exact:true}).fill("Evening light");
    await snap("empty");
    await tool(mode==="before"?"Media":"Assets");
    await btn("Add to timeline",room.locator(".cut-asset").filter({hasText:/villa/i})).click();
    await page.waitForSelector("[data-clip]",{state:"attached"});
    await tool("Generate");
    await room.getByLabel("Prompt",{exact:true}).first().fill("Glide slowly over the pool toward the terrace as golden light moves across the villa.");
    await snap("generate");
    if(mode!=="before"){
      await room.getByLabel("Variants").selectOption("3");
      await room.getByText("Advanced settings",{exact:true}).filter({visible:true}).first().click();
      await room.getByLabel("Denoising steps").fill("13");
      await expect(room.getByLabel("Quality").first()).toHaveValue("custom");
      await tool("AI Director");
      await snap("director");
      await tool("Edit with AI");
      await btn("Compare source and take").click();
      const compare=page.getByRole("dialog",{name:"Compare versions"});
      await btn("Next frame",compare).click();
      await expect(compare.getByLabel("Output frame")).toHaveValue("1");
      await snap("comparison");
      if(mode==="night"){
        await btn("Play",compare).click();
        await expect(compare.getByLabel("Output frame")).toHaveValue("32");
        await compare.locator("select").filter({hasText:"Split screen"}).selectOption("split");
        await snap("split");
      }
      await btn("Close",compare).click();
      await room.getByLabel("From (seconds)").fill(mode==="night"?"0.25":"3");
      await room.getByLabel("To (seconds)").fill(mode==="night"?"1.0":"5");
      await btn("Replace range").click();
      await expect(room.locator("[data-clip]")).toHaveCount(3);
      await snap("edit");
      await btn("Undo").click();
      await expect(room.locator("[data-clip]")).toHaveCount(1);
      await btn("Redo").click();
      await expect(room.locator("[data-clip]")).toHaveCount(3);
      await btn("Export MP4").click();
      await snap("export");
      await btn("Queue MP4",page).click();
      await page.waitForTimeout(1400);
      await tool("Queue");
      await snap("queue");
    }
    await context.close();
    if(recording)await recording.saveAs(join(dir,"workspace.webm"));
  }
  expect(errors).toEqual([]);
} finally {await browser.close();}
