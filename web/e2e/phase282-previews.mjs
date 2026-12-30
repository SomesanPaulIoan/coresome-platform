// Derive responsive WebP files only from the reviewed, authenticated downloads.
import {chromium} from "@playwright/test";
import {createHash} from "node:crypto";
import {join,resolve} from "node:path";
import {mkdirSync,readFileSync,writeFileSync} from "node:fs";
import assert from "node:assert/strict";
const files={
  alpine:"Alpine-native",caribbean:"Caribbean-native",ambre:"Perfume-composition",villa:"Villa-native",
  portrait:"Portrait-native",lucerne:"Lucerne-4k",base:"Klein-base",sdxl:"SDXL",set:"Perfume-set",
};
const receipt=k=>JSON.parse(readFileSync("docs/evidence/phase28-1/browser/"+k+".json")).files;
const authorized=[...receipt("pilot2b"),...receipt("pilot4")];
const out=resolve("web/public/studio282");
mkdirSync(out,{recursive:true});
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results={};
try{
 const page=await browser.newPage();
 for(const [key,file] of Object.entries(files)){
  const path=join(resolve(process.argv[2]),file+".png");
  const source=createHash("sha256").update(readFileSync(path)).digest("hex");
  assert(authorized.some(a=>a.name===file+".png"&&a.sha256===source));
  await page.setContent('<input type="file">');
  await page.locator("input").setInputFiles(path);
  const sizes=["base","set","sdxl"].includes(key)?[424]:[192,680];
  for(const size of sizes){
   const data=await page.locator("input").evaluate(async(input,width)=>{
    const original=await createImageBitmap(input.files[0]);
    const height=Math.round(width*original.height/original.width);
    const dst=await createImageBitmap(original,{resizeWidth:width,resizeHeight:height,resizeQuality:"high"});
    const canvas=document.createElement("canvas");canvas.width=width;canvas.height=height;
    canvas.getContext("2d").drawImage(dst,0,0);original.close();dst.close();
    return canvas.toDataURL("image/webp",width>200?.88:.81);
   },size);
   assert(data.startsWith("data:image/webp;base64,"));
   const bytes=Buffer.from(data.split(",")[1],"base64"),name=key+"-"+size+".webp";
   results[name]={source:file+".png",source_sha256:source,bytes:bytes.length,sha256:createHash("sha256").update(bytes).digest("hex")};
   writeFileSync(join(out,name),bytes);
  }
 }
 writeFileSync("docs/evidence/phase28-2/preview-sources.json",JSON.stringify(results,null,2)+"\n");
}finally{await browser.close();}
