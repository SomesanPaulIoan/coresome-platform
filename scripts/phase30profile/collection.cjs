/** Check the extracted offline collections, including deep links into each anonymous room. */
const assert=require("node:assert/strict");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const pw=require("../../web/node_modules/playwright");
const root=path.resolve(process.argv[2]);
const compact=process.argv.includes("--compact"),i2v=process.argv.includes("--i2v");
const extra=process.argv.includes("--pair")?4:i2v?2:0;
const count=(compact?10:13)+extra;
const env={...process.env,LIBGL_ALWAYS_SOFTWARE:"1",CUDA_VISIBLE_DEVICES:"",MOZ_WEBRENDER:"0",WEBKIT_DISABLE_DMABUF_RENDERER:"1"};
async function check(name){
 const options={env,headless:true};
 if(name==="chromium"){options.channel="chrome";options.args=["--disable-gpu"]}
 if(name==="webkit"&&process.env.REVIEW_WEBKIT)options.executablePath=process.env.REVIEW_WEBKIT;
 const browser=await pw[name].launch(options);
 try{
  const context=await browser.newContext({viewport:{width:1360,height:850},acceptDownloads:true,offline:name!=="webkit"});
  const requests=[],errors=[];
  await context.route(/^https?:/i,route=>route.abort());
  context.on("request",r=>{if(/^https?:/i.test(r.url()))requests.push(r.url())});
  context.on("page",p=>p.on("pageerror",err=>errors.push(err.message)));
  const page=await context.newPage();
  page.setDefaultTimeout(20000);
  await page.goto(pathToFileURL(path.join(root,"index.html")).href,{waitUntil:"domcontentloaded"});
  const chapters=page.locator("#list button");
  assert.equal(await chapters.count(),count);
  let links=0;
  for(let i=0;i<count;i++){
   await chapters.nth(i).click();
   await page.waitForFunction(()=>{
    const v=document.querySelector("video");
    return v.currentSrc===v.src && v.currentSrc===document.getElementById("copy").href && v.readyState>=2 && v.videoWidth>0;
   });
   assert.equal(await page.locator('#list [aria-pressed="true"]').count(),1);
   assert.equal(await page.locator("#problem").isVisible(),false);
   const one=await page.locator("video").evaluate(v=>({fps:active.fps,frames:active.count,seconds:v.duration}));
   assert.ok(Math.abs(one.frames/one.fps-one.seconds)<.001);
   await page.locator("#next").click();
   await page.waitForFunction(fps=>{const v=document.querySelector("video");return !v.seeking&&Math.abs(v.currentTime-1/fps)<.002},one.fps);
   await page.locator("#back").click();
   await page.waitForFunction(()=>!document.querySelector("video").seeking&&document.querySelector("video").currentTime<.002);
   if(await page.locator("#room").isVisible()){
    const href=await page.locator("#room").getAttribute("href");
    assert.ok(/^0(?:1|2|3|4b|5|6)\/index\.html#0[12]$/.test(href));
    const sub=await context.newPage();
    await sub.goto(new URL(href,page.url()).href,{waitUntil:"domcontentloaded"});
    await sub.waitForFunction(()=>document.querySelector("video").readyState>=2);
    assert.equal(await sub.inputValue("#group"),href.slice(-2));
    await sub.waitForFunction(()=>!document.querySelector("video").seeking);
    await sub.locator("#next").click();
    await sub.waitForFunction(()=>{
     const v=document.querySelector("video");
     return v.paused&&!v.seeking&&Math.abs(v.currentTime-1/30)<.002;
    });
    await sub.close();links++;
   }
  }
  assert.equal(links,compact?0:8+extra);
  await page.locator("video").evaluate(v=>{
   v.addEventListener("ended",()=>v.dataset.didEnd="yes",{once:true});
   v.currentTime=v.duration-.25;
  });
  await page.waitForFunction(()=>!document.querySelector("video").seeking);
  await page.locator("video").evaluate(v=>v.play());
  await page.waitForFunction(()=>{
   const v=document.querySelector("video");
   return v.dataset.didEnd==="yes"&&!v.paused&&v.currentTime>.04&&v.currentTime<.75;
  });
  await page.locator("#repeat").uncheck();
  await page.waitForFunction(()=>document.querySelector("video").ended);
  await page.setViewportSize({width:378,height:720});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  if(process.env.COLLECTION_SCREEN && name==="chromium" && !compact){
   await page.setViewportSize({width:1360,height:920});await chapters.nth(0).click();
   await page.waitForFunction(()=>document.querySelector("video").readyState>=2);
   await page.waitForTimeout(500);
   await page.screenshot({path:process.env.COLLECTION_SCREEN});
  }
  assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
  console.log(name,browser.version(),count,"movies",links,"anonymous review links");
 }finally{await browser.close()}
}
(async()=>{for(const n of ["chromium","firefox","webkit"])await check(n)})().catch(err=>{console.error(err);process.exitCode=1});
