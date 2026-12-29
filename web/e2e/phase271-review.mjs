// Exercise the actual offline package in a fresh browser, without a local server.
import {chromium,expect} from "@playwright/test";
import {resolve, join} from "node:path";
import {pathToFileURL} from "node:url";
import {writeFileSync} from "node:fs";

const root=resolve(process.argv[2]);
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try {
  const page=await browser.newPage({viewport:{width:1440,height:1010}});
  const errors=[];
  page.on("pageerror",error=>errors.push(error.name));
  await page.goto(pathToFileURL(join(root,"Review.html")).href);
  await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>v.readyState>=2));
  await page.click("#play");
  await page.waitForFunction(()=>document.querySelector("#b").currentTime>1);
  await page.click("#play");
  await page.locator("#seek").evaluate(s=>{s.value=420;s.dispatchEvent(new Event("input"))});
  const verify=async index=>page.waitForFunction(i=>[...document.querySelectorAll("video")].every(
    v=>!v.seeking&&v.readyState>=2&&Math.abs(v.currentTime-i/60)<.001),index);
  await verify(420);
  await page.screenshot({path:join(root,"Review.png"),fullPage:true});
  await page.click("#next");
  await verify(421);
  await page.selectOption("#right","web");
  await verify(421);
  await expect(page.locator("#download")).toHaveAttribute("href","web.mp4");
  await page.selectOption("#left","original");
  await verify(421);
  await page.setViewportSize({width:390,height:844});
  await page.selectOption("#zoom","2");
  await page.screenshot({path:join(root,"Review-mobile.png"),fullPage:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  expect(errors).toEqual([]);
  writeFileSync(join(root,"viewer.json"),JSON.stringify({browser:browser.version(),offline:true,seek:420,step:421,errors},null,2));
}finally{await browser.close()}
