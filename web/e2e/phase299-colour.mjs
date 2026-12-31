import {chromium} from "@playwright/test";
import {join} from "node:path";
import {readFileSync,writeFileSync} from "node:fs";
const dir=process.argv[2],file=join(dir,"measure.json");
const rows=JSON.parse(readFileSync(file,"utf8"));
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try{
  const page=await browser.newPage({offline:true});
  for(const name of Object.keys(rows)){
    const data=readFileSync(join(dir,name)).toString("base64");
    await page.setContent('<video preload="auto" muted src="data:video/mp4;base64,'+data+'"></video>');
    const video=page.locator("video");
    await video.waitFor({state:"attached"});
    await page.waitForFunction(()=>document.querySelector("video")?.readyState>=2);
    rows[name].chrome=await video.evaluate(v=>{
      const c=document.createElement("canvas");
      c.width=v.videoWidth;c.height=v.videoHeight;
      const ctx=c.getContext("2d",{willReadFrequently:true,colorSpace:"srgb"});
      ctx.drawImage(v,0,0);
      return Array.from({length:16},(_,n)=>Array.from(ctx.getImageData(c.width*(n%4+.5)/4,
        c.height*(Math.floor(n/4)+.5)/4,1,1).data.slice(0,3)));
    });
  }
  writeFileSync(file,JSON.stringify(rows)+"\n");
}finally{await browser.close();}
