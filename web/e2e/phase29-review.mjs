import {chromium,expect} from "@playwright/test";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const directory = process.argv[2];
if (!directory) throw new Error("Provide the extracted founder archive directory");
(async()=>{
 const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
 try{
 const page=await browser.newPage({viewport:{width:1250,height:950}});
 const errors=[];
 page.on("pageerror",err=>errors.push(err.message));
 await page.goto(pathToFileURL(resolve(directory,"index.html")).href);
 await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>v.readyState>=1),{}, {timeout:14000});
 const info=await page.locator("video").evaluateAll(v=>v.map(t=>[t.videoWidth,t.videoHeight,+t.duration.toFixed(2)]));
 console.log(info);
 expect(info.length).toBe(13);
 const clocks = await page.locator('video[src="inputs/source.mp4"], video[src$="/detail-4x.mp4"]').evaluateAll(
   videos => videos.map(t => [t.videoWidth, t.videoHeight, t.duration]));
 expect(clocks).toEqual([[832,480,3.0625],[3328,1920,3.0625]]);
 for(const video of await page.locator("video").all()){
   await video.evaluate(async t=>{t.muted=true;await t.play();});
   await expect.poll(()=>video.evaluate(t=>t.currentTime)).toBeGreaterThan(0);
   await video.evaluate(t=>t.pause());
 }
 await page.locator("img").evaluateAll(imgs=>Promise.all(imgs.map(el=>{el.loading="eager";return el.decode()})));
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(1250);
 await page.setViewportSize({width:390,height:850});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(390);
 expect(errors).toEqual([]);
 console.log("Playback, screenshots and mobile width passed");
 }finally{await browser.close()}
})()
