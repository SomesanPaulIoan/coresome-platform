import { chromium,firefox } from "@playwright/test";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import {readFile} from "node:fs/promises";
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
    await page.locator("#blind").click();
    const jury=page.locator("#contest");
    const captions=await jury.locator("figcaption").allTextContents();
    assert(captions.length>=2);assert.deepEqual(captions,["A","B","C"].slice(0,captions.length));
    await page.waitForFunction(()=>[...document.querySelectorAll("#contest img")].every(i=>i.naturalWidth>0));
    await page.screenshot({path:join(out,key+"-blind.png")});
    await jury.locator("select").first().selectOption("4");
    await page.locator("#reveal").click();
    assert((await jury.locator("figcaption").first().textContent()).includes("RTX"));
    await page.locator("#forward").click();await page.locator("#backward").click();
    assert.equal(await jury.locator("select").first().inputValue(),"4");
    await page.locator("#leave").click();
    await page.locator("#tabs").getByText("Perechi",{exact:true}).click();
    await page.locator("#grid button").first().click();
    await page.waitForFunction(()=>document.querySelectorAll("#frames img").length>=2&&[...document.querySelectorAll("#frames img")].every(i=>i.naturalWidth>0));
    await page.screenshot({path:join(out,key+"-pairs.png")});
    await page.locator("#notes").fill("Identity review");
    await page.locator("#next").click();await page.locator("#previous").click();
    assert.equal(await page.locator("#notes").inputValue(),"Identity review");
    await page.locator("#close").click();
    await page.locator("#device").selectOption("RTX 5080");
    assert.equal(await page.locator("#grid button").filter({hasText:"RTX 4080"}).count(),0);
    await page.locator("#grid button").filter({hasText:"AfterRestore"}).click();
    assert.equal(await page.locator("#frames figure").count(),2);
    assert.deepEqual(await page.locator("#frames figcaption").evaluateAll(els=>els.map(e=>e.textContent.split(" · ").slice(0,2))),[["Klein","RTX 5080"],["Klein","RTX 4080"]]);
    await page.screenshot({path:join(out,key+"-recovery.png")});
    await page.locator("#close").click();
    await page.locator("#grid button").filter({hasText:"A06"}).first().click();
    for(const choice of ["Klein · RTX 4080 SUPER","Klein Base · RTX 4080 SUPER"]){
      await page.locator("#compare").selectOption(choice);
      assert((await page.locator("#frames figcaption").last().innerText()).startsWith(choice));
    }
    await page.locator("#close").click();
    const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#save").click()]);
    assert.equal(download.suggestedFilename(),"evaluare.json");
    const ratings=JSON.parse(await readFile(await download.path(),"utf8"));
    assert(Object.values(ratings.comparisons).some(r=>r.revealed&&Object.values(r.ratings).includes(4)));
    assert(Object.values(ratings.notes).includes("Identity review"));
    await page.setViewportSize({width:390,height:844});await page.evaluate(()=>window.scrollTo(0,0));
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.deepEqual(errors,[]);
    console.log(key,"offline, film metadata, pairing, navigation and notes verified");
  }finally{await browser.close();}
}
