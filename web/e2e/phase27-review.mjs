// Review local delivery files in a real decoder. No network access or credentials.
import {chromium} from "@playwright/test";
import {pathToFileURL} from "node:url";
import {resolve,join} from "node:path";
import {mkdirSync,writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const root=resolve(process.argv[2]),out=resolve(process.argv[3]);
mkdirSync(out,{mode:0o700});
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results={};
try{
  const page=await browser.newPage({viewport:{width:1280,height:720}});
  const files=process.argv.includes("--physical") ? ["Ridge-4K60-RTX4080SUPER"] :
    ["combined","baseline","spatial","motion","original",...(process.argv.includes("--delivery")?["web","mobile","fullhd"]:[])];
  for(const name of files){
    await page.goto(pathToFileURL(join(root,name+".mp4")).href);
    const video=page.locator("video");
    await video.evaluate(async v=>{v.pause();v.currentTime=0;v.muted=true;await v.play()});
    await page.waitForFunction(()=>document.querySelector("video")?.ended,null,{timeout:60000});
    const result=await video.evaluate(v=>{
      const q=v.getVideoPlaybackQuality();
      return {duration:v.duration,width:v.videoWidth,height:v.videoHeight,
              presentedAndDropped:q.totalVideoFrames,dropped:q.droppedVideoFrames,error:v.error?.code};
    });
    assert(!result.error&&Math.abs(result.duration-18.25)<.017&&result.presentedAndDropped>0);
    results[name]=result;
    for(const [second,zoom] of [[1,false],[1,true],[7,true],[13,false],[17,true]]){
      await video.evaluate(async(v,{second,zoom})=>{
        await new Promise(resolve=>{v.onseeked=resolve;v.currentTime=second});
        Object.assign(v.style,{objectFit:"contain",transform:zoom?"scale(3)":"none"});
        v.controls=false;
      },{second,zoom});
      await page.waitForTimeout(200);
      await page.screenshot({path:join(out,name+"-"+second+(zoom?"-detail":"")+".png")});
    }
    writeFileSync(join(out,"playback.json"),JSON.stringify(results,null,2));
  }
}finally{await browser.close()}
