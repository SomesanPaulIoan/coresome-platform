import { chromium,firefox } from "@playwright/test";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import assert from "node:assert/strict";
const [, , src,out]=process.argv;
for(const engine of [chromium,firefox]){
  const browser=await engine.launch(engine===chromium?{channel:"chrome",args:["--disable-gpu"]}:{});
  try{
    const page=await browser.newPage({viewport:{width:1460,height:940},offline:true});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("request",r=>{if(/^https?:/.test(r.url()))errors.push("Network access");});
    await page.goto(pathToFileURL(resolve(src,"index.html")).href);
    assert(await page.locator("#grid button").count()>=117);
    await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>v.readyState>=1),null,{timeout:15000});
    const key=engine.name();
    await page.screenshot({path:join(out,key+"-gallery.png")});
    await page.locator("#tabs").getByText("Perechi",{exact:true}).click();
    await page.locator("#grid button").first().click();
    await page.waitForFunction(()=>document.querySelectorAll("#frames img").length>=2&&[...document.querySelectorAll("#frames img")].every(i=>i.naturalWidth>0));
    await page.screenshot({path:join(out,key+"-pairs.png")});
    await page.locator("#notes").fill("Identity review");
    await page.locator("#next").click();await page.locator("#previous").click();
    assert.equal(await page.locator("#notes").inputValue(),"Identity review");
    await page.locator("#close").click();
    const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#save").click()]);
    assert.equal(download.suggestedFilename(),"evaluare.json");
    await page.setViewportSize({width:390,height:844});await page.evaluate(()=>window.scrollTo(0,0));
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.deepEqual(errors,[]);
    console.log(key,"offline, film metadata, pairing, navigation and notes verified");
  }finally{await browser.close();}
}
