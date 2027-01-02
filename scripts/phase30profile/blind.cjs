/** Browser checks with network disabled. No pixels or routing keys are uploaded. */
const assert=require("node:assert/strict");
const path=require("node:path"),fs=require("node:fs/promises");
const {pathToFileURL}=require("node:url");
const pw=require("../../web/node_modules/playwright");
const root=path.resolve(process.argv[2]);
const codes=process.argv[3]??"ABC";
assert.ok(["AB","ABC"].includes(codes));
const env={...process.env,LIBGL_ALWAYS_SOFTWARE:"1",CUDA_VISIBLE_DEVICES:"",MOZ_WEBRENDER:"0",WEBKIT_DISABLE_DMABUF_RENDERER:"1"};
async function check(name){
 const opts={env,headless:true};
 if(name==="chromium"){opts.channel="chrome";opts.args=["--disable-gpu"]}
 if(name==="webkit"&&process.env.REVIEW_WEBKIT)opts.executablePath=process.env.REVIEW_WEBKIT;
 const browser=await pw[name].launch(opts);
 try{
  const page=await browser.newPage({viewport:{width:1360,height:850},acceptDownloads:true});
  const network=[],errors=[];
  page.setDefaultTimeout(12000);
  await page.route(/^https?:/i,route=>route.abort());
  page.on("pageerror",err=>errors.push(err.message));
  page.on("request",r=>{if(/^https?:/i.test(r.url()))network.push(r.url())});
  await page.goto(pathToFileURL(path.join(root,"index.html")).href,{waitUntil:"domcontentloaded"});
  const ready=async (width,height=1080)=>page.waitForFunction(([w,h])=>{
   const player=document.querySelector("video");
   return player.videoWidth===w&&player.videoHeight===h&&player.readyState>=2&&player.currentSrc===player.src
  },[width,height]);
  assert.equal(await page.locator("#tabs button").count(),codes.length+1);
  assert.equal(await page.locator("#choices button").count(),codes.length+2);
  await ready(960*codes.length,540);
  const seek=async seconds=>page.waitForFunction(t=>{
   const v=document.querySelector("video");
   return !v.seeking&&v.paused&&Math.abs(v.currentTime-t)<.002;
  },seconds);
  await seek(0);
  await page.locator("#next").click();await seek(1/30);
  await page.locator("#back").click();await seek(0);
  await page.locator("video").evaluate(v=>v.play());
  await page.waitForFunction(()=>document.querySelector("video").currentTime>.08);
  await page.locator("#next").click();
  await page.waitForFunction(()=>document.querySelector("video").paused&&!document.querySelector("video").seeking);
  for(const key of codes){
   await page.locator('#tabs [data-code="'+key+'"]').click();
   await ready(1920);
   assert.ok((await page.locator("#download").getAttribute("href")).endsWith("/"+key+"-play.mp4"));
  }
  await page.locator("#native").check();
  await ready(1920);
  assert.ok((await page.locator("#download").getAttribute("href")).endsWith("/"+codes.at(-1)+"-native.mp4"));
  await page.locator('#choices [data-code="tie"]').click();
  await page.fill("#notes","probe");
  await page.selectOption("#group","02");
  await ready(960*codes.length,540);
  assert.equal(await page.inputValue("#notes"),"");
  await page.selectOption("#group","01");
  assert.equal(await page.inputValue("#notes"),"probe");
  const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#save").click()]);
  const votes=JSON.parse(await fs.readFile(await download.path(),"utf8"));
  assert.equal(votes.results["01"].choice,"tie");
  assert.equal(votes.results["02"].choice,null);
  await page.setViewportSize({width:378,height:720});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
  console.log(JSON.stringify({name,version:browser.version(),playback:true,download:true,network:0}));
 }finally{await browser.close()}
}
(async()=>{for(const name of ["chromium","firefox","webkit"])await check(name)})().catch(err=>{console.error(err);process.exitCode=1});
