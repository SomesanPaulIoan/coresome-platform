// Private QA contact sheets. Read only the browser downloads and take exact 1:1 windows.
import {chromium} from "@playwright/test";
import {resolve,join} from "node:path";
import {mkdirSync,writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const [, , source,dest,...keys]=process.argv;
const out=resolve(dest);
mkdirSync(out,{recursive:true,mode:0o700});
const subjects={
  caribbean:[[.28,.315],[.62,.64],[.375,.375]],
  alpine:[[.48,.29],[.45,.75],[.56,.375]],
  villa:[[.68,.54],[.42,.66],[.375,.375]],
  portrait:[[.45,.43],[.715,.427],[.375,.375]],
  perfume:[[.71,.365],[.346,.43],[.375,.375]],
  lucerne:[[.48,.57],[.67,.67],[.375,.375]]
};
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try{
  for(const key of keys){
    assert(Object.hasOwn(subjects,key));
    const page=await browser.newPage();
    await page.route("**/*",route=>route.abort());
    await page.setContent('<input type=file multiple>');
    const files=[["perfume","lucerne"].includes(key)?"before":"2048","4k","8k"].map(n=>resolve(source,key+"-"+n+".png"));
    await page.locator("input").setInputFiles(files);
    const result=await page.evaluate(async points=>{
      const [a,b,c]=await Promise.all([...document.querySelector("input").files].map(f=>createImageBitmap(f)));
      const n=c.width/a.width;
      if(![4,8].includes(n)||a.height*n!==c.height||b.width*2!==c.width||b.height*2!==c.height)
        throw Error("Source and result dimensions disagree");
      const image=(w,h)=>{const el=document.createElement("canvas");el.width=w;el.height=h;return el.getContext("2d")};
      const review=image(1312,3*374);
      review.fillStyle="#151719";review.fillRect(0,0,1312,1122);
      review.fillStyle="#f1f3f5";review.font="16px system-ui";
      const crops=[];
      for(const [i,[u,v]] of points.entries()){
        const span=320/n,x=Math.round(a.width*u)-span/2,y=Math.round(a.height*v)-span/2;
        const margin=i*374;
        for(const [j,label] of ["Source · 100%","4K · 100%","Browser resize · "+n+"×","8K · 100%"].entries()){
          const sample=[a,b,a,c][j],scale=[1,n/2,1,n][j],size=j===2?320:scale*span;
          const tile=image(size,size);
          tile.imageSmoothingQuality="high";
          tile.drawImage(sample,x*scale,y*scale,span*scale,span*scale,0,0,size,size);
          const inset=(320-size)/2;
          review.fillText(label,j*328+4,margin+27);
          review.drawImage(tile.canvas,j*328+4+inset,margin+42+inset);
          if(j!==2)crops.push([sample.width,x*scale,y*scale,tile.canvas.toDataURL().split(",")[1]]);
        }
      }
      for(const bitmap of [a,b,c])bitmap.close();
      return {crops,sheet:review.canvas.toDataURL().split(",")[1]};
    },subjects[key]);
    writeFileSync(join(out,key+".png"),Buffer.from(result.sheet,"base64"));
    for(const [w,x,y,data] of result.crops)writeFileSync(join(out,[key,w,x,y].join("-")+".png"),Buffer.from(data,"base64"));
    console.log("Inspected",key);
    await page.close();
  }
}finally{await browser.close()}
