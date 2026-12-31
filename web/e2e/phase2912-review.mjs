import {chromium,expect} from "@playwright/test";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {writeFileSync,mkdirSync,existsSync} from "node:fs";
import assert from "node:assert/strict";
const [folder,out]=process.argv.slice(2);
const url=pathToFileURL(resolve(folder,"index.html")).href;
mkdirSync(out,{recursive:true});
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try{
 for(const width of [1440,390]){
  const context=await browser.newContext({viewport:{width,height:width===390?844:980}});
  const page=await context.newPage(),errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("request",r=>{if(!r.url().startsWith("file:"))errors.push("Network request")});
  page.setDefaultTimeout(15000);
  await page.goto(url);
  const items=await page.evaluate(()=>JSON.parse(document.querySelector("#data").textContent).items);
  assert.equal(items.filter(i=>i.group==="Premieres").length,12);
  for(const name of ["rime", "rime-15", "ember", "editing-plus", "silk-coast", "road", "villa", "glass"]){
    assert(items.some(i=>i.file.split("/").at(-1)===name+".mp4"),name);
  }
  const links=await page.locator("#documents a").evaluateAll(els=>els.map(el=>el.getAttribute("href")));
  for(const path of links)assert(existsSync(join(folder,path)),path);
  for(const item of items)for(const path of [item.file,item.other,item.poster,item.poster2,item.receipt].filter(Boolean)){
    assert(!path.includes("..")&&existsSync(join(folder,path)),path);
  }
  await expect(page.locator("#title")).toHaveText("Néri");
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  await page.screenshot({path:join(out,width+"-home.png")});
  await page.locator("#play").click();
  await expect.poll(()=>page.locator("#a").evaluate(v=>v.currentTime)).toBeGreaterThan(.3);
  await page.locator("#play").click();
  await page.locator("#next").click();
  await page.locator("#search").fill("Thyra in miniature");
  await page.locator("#cards button").first().click();
  await expect(page.locator("#title")).toHaveText("Thyra in miniature");
  await page.locator("#chapters").selectOption({index:2});
  await expect.poll(()=>page.evaluate(()=>Math.abs(a.currentTime-10))).toBeLessThan(.02);
  await page.locator("#pace").selectOption(".5");
  assert.equal(await page.evaluate(()=>a.playbackRate),.5);
  await page.locator("#pace").selectOption("1");
  const checks=[];
  for(const group of new Set(items.map(i=>i.group))){
    await page.locator("#filters button").filter({hasText:new RegExp("^"+group+"$")}).click();
    await expect(page.locator("#cards button").first()).toBeVisible();
    assert.equal(await page.locator("#cards button").count(),items.filter(x=>x.group===group).length);
  }
  if(items.some(i=>i.group==="Finishing")){
    for(const text of ["Fabric and faces · Actual-size crops","Refine the outline","Road motion"]){
      await page.locator("#search").fill(text);
      await page.locator("#cards button").first().click();
      await expect(page.locator("#title")).toHaveText(text);
      await expect.poll(()=>page.evaluate(()=>[a,b].every(v=>v.readyState>=2))).toBeTruthy();
      await page.locator("#wipe").fill("31");
      await page.locator("#seek").fill("1");
      await expect.poll(()=>page.evaluate(()=>Math.abs(b.currentTime-1))).toBeLessThan(.06);
      await page.locator("#play").click();
      await expect.poll(()=>page.evaluate(()=>a.currentTime)).toBeGreaterThan(1.45);
      await page.locator("#play").click();
      const delta=await page.evaluate(()=>Math.abs(a.currentTime-b.currentTime));
      assert(delta<1/24,delta);
      await expect(page.locator("#alert")).toBeEmpty();
      checks.push({text,delta});
    }
    await page.screenshot({path:join(out,width+"-pair.png")});
  }
  assert.deepEqual(errors,[]);
  writeFileSync(join(out,width+".json"),JSON.stringify({width,items:items.length,checks,errors},null,2));
  await context.close();
 }
}finally{await browser.close()}
