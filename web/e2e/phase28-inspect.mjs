// Offline, lossless 1:1 inspection windows. No creative processing or network.
import {chromium} from "@playwright/test";
import {resolve,join} from "node:path";
import {mkdirSync,writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const [, , source,dest,...keys]=process.argv;
const out=resolve(dest);
mkdirSync(out,{recursive:true,mode:0o700});
const subjects={
  perfume:["perfume-composite-native",.71,.365,.346,.43],
  caribbean:["caribbean-edit",.865,.48,.36,.29],
  alpine:["alpine-native",.48,.29,.45,.75],
  villa:["villa-native",.68,.54,.42,.66],
  portrait:["portrait-native",.45,.43,.715,.427],
  lucerne:["lucerne-original",.48,.57,.67,.67]
};
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try{
  for(const key of keys){
    assert(Object.hasOwn(subjects,key));
    const [base,...points]=subjects[key];
    const page=await browser.newPage();
    await page.route("**/*",route=>route.abort());
    await page.setContent('<input type=file multiple>');
    await page.locator("input").setInputFiles([base,key+"-4x"].map(n=>resolve(source,n+".png")));
    const result=await page.evaluate(async points=>{
      const [a,b]=await Promise.all([...document.querySelector("input").files].map(f=>createImageBitmap(f)));
      if(a.width*4!==b.width||a.height*4!==b.height)throw Error("Dimensions changed");
      const image=(w,h)=>{const c=document.createElement("canvas");c.width=w;c.height=h;return c.getContext("2d")};
      const review=image(1280,2*468);
      review.fillStyle="#151719";review.fillRect(0,0,1280,936);review.fillStyle="white";review.font="18px system-ui";
      const crops=[];
      for(let r=0;r<2;r++){
        const x=Math.round(a.width*points[2*r])-52,y=Math.round(a.height*points[2*r+1])-52;
        const left=image(104,104),middle=image(416,416),right=image(416,416);
        left.drawImage(a,x,y,104,104,0,0,104,104);
        middle.imageSmoothingQuality="high";
        middle.drawImage(a,x,y,104,104,0,0,416,416);
        right.drawImage(b,4*x,4*y,416,416,0,0,416,416);
        const offset=r*468;
        for(const [j,label] of ["Source at 100%","Browser resize · 4×","Neural enhancement · 4× at 100%"].entries()){
          review.fillText(label,j*424+8,offset+31);
          const inset=j?0:156;
          review.drawImage([left,middle,right][j].canvas,j*424+8+inset,offset+44+inset);
        }
        crops.push([x,y,right.canvas.toDataURL().split(",")[1]]);
      }
      return {crops,sheet:review.canvas.toDataURL().split(",")[1]};
    },points);
    writeFileSync(join(out,key+".png"),Buffer.from(result.sheet,"base64"));
    for(const [x,y,data] of result.crops)writeFileSync(join(out,key+"-"+4*x+"-"+4*y+".png"),Buffer.from(data,"base64"));
    console.log("Inspected",key);
    await page.close();
  }
}finally{await browser.close()}
