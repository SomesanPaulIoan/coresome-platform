// Test the production build on loopback. Only public, previously cached catalog
// GET responses are served. No cookies, credentials, mutations or GPU traffic.
import {chromium, expect} from "@playwright/test";
import {createServer} from "node:http";
import {existsSync, readFileSync as read, statSync, writeFileSync} from "node:fs";
import {resolve,extname,sep} from "node:path";
import {gzipSync} from "node:zlib";
const cache=process.env.PUBLIC_CACHE;
if(!cache) throw Error("Set PUBLIC_CACHE to the phase24-visual public response directory");
const root=resolve(process.env.DIST || "web/dist");
const mime={".html":"text/html",".woff2":"font/woff2",".svg":"image/svg+xml",".css":"text/css",".js":"application/javascript",".jpg":"image/jpeg",".png":"image/png"};
const server=createServer((req,res)=>{
 if(req.method!=="GET")return res.writeHead(405).end();
 const path=new URL(req.url,"http://localhost").pathname;
 if(path.startsWith("/api/")){
   const client=path==="/api/v1/auth/session";
   if(!client&&!["/api/v1/public/models","/api/v1/public/apps"].includes(path))return res.writeHead(404).end();
   res.setHeader("Content-Type","application/json");
   res.setHeader("Content-Encoding","gzip");
   return res.end(gzipSync(client?'{"authenticated":false}':read(resolve(cache,encodeURIComponent(path)))));
 }
 const file=resolve(root,"."+path);
 const target=file.startsWith(root+sep)&&existsSync(file)&&statSync(file).isFile()?file:root+"/index.html";
 const suffix=extname(target);
 res.setHeader("Content-Type",mime[suffix]||"application/octet-stream");
 const data=read(target);
 if([".js",".css",".html"].includes(suffix)){
   res.setHeader("Content-Encoding","gzip");
   return res.end(gzipSync(data));
 }
 res.end(data);
});
await new Promise(r=>server.listen(0,"127.0.0.1",r));
const browser=await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results=[];
try{
 for(const slow of [false,true]){
   const page=await browser.newPage({viewport:{width:slow?390:1440,height:slow?844:960},reducedMotion:"reduce"});
   page.setDefaultTimeout(45000);
   const cdp=await page.context().newCDPSession(page);
   await cdp.send("Network.enable");
   if(slow)await cdp.send("Network.emulateNetworkConditions",{offline:false,latency:150,downloadThroughput:188000,uploadThroughput:64000});
   await page.addInitScript(()=>{
    window.cls=0;window.shifts=[];
    new PerformanceObserver(l=>l.getEntries().forEach(e=>{if(!e.hadRecentInput){window.cls+=e.value;window.shifts.push([e.value,...e.sources.map(s=>s.node?.className||s.node?.tagName)])}})).observe({type:"layout-shift",buffered:true});
   });
   const requests=[];
   page.on("request",r=>requests.push(new URL(r.url()).pathname));
   await page.goto("http://127.0.0.1:"+server.address().port+"/apps");
   const video=page.locator('a[href="/apps/video"]').first();
   await expect(video).toBeVisible();
   await expect(page.locator(".discovery")).toHaveAttribute("aria-busy","false");
   await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.querySelectorAll(".discovery img")].map(img=>img.decode()));});
   const ready=await page.evaluate(()=>Math.round(performance.now()));
   await video.focus();
   const begin=performance.now();
   await video.press("Enter");
   await expect(page.locator(".model-gallery").first()).toBeVisible();
   const transition=Math.round(performance.now()-begin);
   await page.waitForTimeout(650);
   const data=await page.evaluate(()=>({
     shifts:window.shifts,shiftSum:Number(window.cls.toFixed(5)),
     scriptTransferBytes:performance.getEntriesByType("resource").filter(e=>e.name.endsWith(".js")).reduce((t,e)=>t+e.transferSize,0),
     posters:performance.getEntriesByType("resource").filter(e=>e.name.endsWith(".jpg")).map(e=>[e.name.split("/").pop(),e.transferSize])
   }));
   const clips=requests.filter(r=>r.endsWith(".mp4")).length;
   expect(clips).toBe(0);
   results.push({profile:slow?"390px · 150 ms · 188000 bytes/s":"1440px · unthrottled",catalog_ready_with_posters_ms:ready,
     video_transition_ms:transition,background_video_requests:clips,catalog_gets:requests.filter(r=>r.includes("/public/")).length,...data});
   await page.close();
 }
} finally {await browser.close();server.close();}
writeFileSync(process.argv[2]||"docs/evidence/phase24-1/route-performance.json",JSON.stringify(results,null,2)+"\n");
