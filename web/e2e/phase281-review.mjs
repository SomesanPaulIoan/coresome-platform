// Offline layout review and private draft artwork using only the verified production exports.
import {chromium} from "@playwright/test";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import {mkdirSync,existsSync} from "node:fs";
import assert from "node:assert/strict";
const out=resolve(process.argv[2]), proofs=resolve(process.argv[3]);
assert(existsSync(join(out,"index.html")));
const art=join(out,"Presentation");
mkdirSync(art,{recursive:true});
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const gallery=pathToFileURL(join(out,"index.html")).href;
try{
 const page=await browser.newPage();
 await page.route(/^https?:/,r=>r.abort());
 for(const width of [1440,390]){
   await page.setViewportSize({width,height:width>500?1000:844});
   await page.goto(gallery);
   await page.evaluate(async()=>{
     for(const image of document.images){image.loading="eager";await image.decode();}
     if(document.documentElement.scrollWidth>innerWidth)throw Error("Horizontal overflow");
   });
   assert.equal(await page.locator("article").count(),6);
   await page.screenshot({path:join(proofs,"review-"+width+".png"),fullPage:true});
 }
 await page.setViewportSize({width:1200,height:1500});
 for(const [name,file,kicker,title,subtitle,color] of [
   ["01-Ambre","Perfume-composition.png","PRODUCT PHOTOGRAPHY","Type meets light","Original packshot, generated set and editable type.", "#ebd6b8"],
   ["02-Island","Caribbean-native.png","LANDSCAPE","Island light","2048 × 2048 native  /  8192 × 8192 AI enhanced", "#98e8d2"],
   ["03-Architecture","Villa-native.png","ARCHITECTURE","Open house","Generate, compare and refine in one workspace.", "#ece1cd"]]){
   await page.goto(gallery);
   await page.evaluate(([file,kicker,title,subtitle,color])=>{
     const image=new Image();image.src="Masters/"+file;
     document.body.innerHTML='<header><b>Coresome</b><span>Image Studio</span></header><main></main><footer><div></div><strong></strong><p></p></footer>';
     document.querySelector("main").append(image);
     document.querySelector("footer div").textContent=kicker;document.querySelector("footer strong").textContent=title;
     document.querySelector("footer p").textContent=subtitle;
     const css=document.createElement("style");css.textContent=`
     body{padding:0;margin:0;background:#111719;color:#f8f6f1} header{padding:0 56px;font:38px system-ui;height:112px;border:0}
     header span{font:32px system-ui;text-transform:none;letter-spacing:0;color:${color}}
     main{display:block;width:1200px;height:1100px;background:#111719}
     main img{width:1100px;height:1100px;object-fit:contain;margin:auto}
     footer{height:288px;display:block;margin:0;padding:40px 56px;border:0;letter-spacing:0;text-transform:none;color:#f8f6f1}
     footer div{color:${color};font:600 23px system-ui;letter-spacing:4px}footer strong{display:block;font:84px/1.26 Georgia,serif;letter-spacing:-3px}
     footer p{margin:8px 0;font:32px/1.35 system-ui;color:#d0d5d3}`;document.head.append(css);
     return image.decode();
   },[file,kicker,title,subtitle,color]);
   await page.screenshot({path:join(art,name+".png")});
 }
}finally{await browser.close()}
