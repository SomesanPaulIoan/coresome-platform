/** Browser checks for a locally extracted room. No server, extensions, uploads or credentials. */
const assert=require("node:assert/strict")
const path=require("node:path")
const fs=require("node:fs/promises")
const { pathToFileURL,fileURLToPath }=require("node:url")
const pw=require("../../web/node_modules/playwright")
const input=path.resolve(process.argv[2])
const home=pathToFileURL(path.join(input,"index.html")).href
const env={...process.env,LIBGL_ALWAYS_SOFTWARE:"1",CUDA_VISIBLE_DEVICES:"",MOZ_WEBRENDER:"0",WEBKIT_DISABLE_DMABUF_RENDERER:"1"}
async function check(name) {
 const opts={env,headless:true}
 if(name==="chromium"){opts.channel="chrome";opts.args=["--disable-gpu"]}
 if(name==="webkit"&&process.env.REVIEW_WEBKIT)opts.executablePath=process.env.REVIEW_WEBKIT
 const browser=await pw[name].launch(opts)
 try{
  const page=await browser.newPage({viewport:{width:1390,height:890},acceptDownloads:true})
  const errors=[],network=[]
  page.setDefaultTimeout(7500)
  await page.route(/^https?:/i,route=>route.abort())
  page.on("pageerror",e=>errors.push(e.message))
  page.on("request",r=>{if(/^https?:/.test(r.url()))network.push(r.url())})
  await page.goto(home,{waitUntil:"domcontentloaded"})
  const manifest=await page.locator("#data").textContent().then(JSON.parse)
  for(const entry of manifest.items.filter(x=>x.sources.length===2))
   assert.match(entry.subtitle,/^Comparison \d+$/)
  const paths=manifest.items.flatMap(x=>x.sources.flatMap(s=>s.record?[s.file,s.record]:[s.file]))
  for(const file of [...paths,...manifest.links.map(x=>x[1])]){
   assert.ok(path.resolve(input,file).startsWith(input+path.sep))
   assert.ok((await fs.stat(path.join(input,file))).size>0)
  }
  assert.equal(await page.locator("#info a").count(),0)
  await page.locator("#primary").click()
  const playback=await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>v.currentTime>.25&&v.readyState>=2),null,{timeout:5500}).then(()=>true,()=>false)
  if(playback)await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>v.currentTime>1.3)&&Math.abs(document.querySelectorAll("video")[0].currentTime-document.querySelectorAll("video")[1].currentTime)<.065)
  const stats=await page.evaluate(()=>[...document.querySelectorAll("video")].map(v=>({time:v.currentTime,code:v.error?.code||0,codec:v.canPlayType('video/mp4; codecs="avc1.640028"')})))
  assert.ok(playback,"Require two decoded source streams")
  await page.locator("#primary").click()
  await page.locator("#time").evaluate(s=>{s.value=2.625;s.dispatchEvent(new Event("input"))})
  await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>!v.seeking&&v.paused&&Math.abs(v.currentTime-2.625)<.07))
  await page.locator('[data-view="B"]').click()
  assert.equal(await page.locator("video:visible").count(),1)
  await page.locator('[data-pick="Neither"]').click()
  await page.locator("#reveal").click()
  assert.equal(await page.locator("#info a").count(),4)
  const [download]=await Promise.all([page.waitForEvent("download"),page.locator("#save").click()])
  const contents=JSON.parse(await fs.readFile(await download.path(),"utf8"))
  assert.equal(contents.length,1)
  assert.equal(contents[0].revealedBeforeVote,false)
  assert.equal(contents[0].choice,"Neither")
  if(manifest.items.some(i=>i.group==="Blind · continuity")){
   await page.selectOption("#category","Blind · continuity")
   await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>v.readyState>=1&&v.duration===30))
   await page.locator("#boundaries button").nth(2).click()
   await page.waitForFunction(()=>[...document.querySelectorAll("video")].every(v=>v.currentTime>15&&v.currentTime<19&&!v.paused))
   await page.locator("#primary").click()
   assert.equal(await page.locator("#info a").count(),0)
  }
  await page.setViewportSize({width:378,height:720})
  for(const label of new Set(manifest.items.map(x=>x.group))){
   await page.selectOption("#category",label)
   assert.equal(await page.locator("#list button").count(),manifest.items.filter(x=>x.group===label).length)
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  }
  for(const [,file] of manifest.links.filter(([,file])=>file.endsWith(".html"))){
   await page.goto(pathToFileURL(path.join(input,file)).href)
   assert.equal(await page.locator("main h1").count(),1)
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   if(file==="motion.html"){
    const records=await page.locator("#evidence").textContent().then(JSON.parse)
    for(const [index,row] of records.entries()){
     assert.equal(row.fps*30,row.boxes.length)
     await page.locator("#take").selectOption({index})
     await page.waitForFunction(()=>document.querySelector("video").readyState>=2)
     const extra=await page.locator("#extra button").count()
     assert.equal(extra,row.alerts.length)
     if(extra){
      await page.locator("#extra button").first().click()
      assert.equal(await page.locator("#number").textContent(),String(row.alerts[0]))
      assert.ok(Number(await page.locator("#bodies").textContent())>3)
     }
     await page.locator("#joins button").last().click()
     await page.locator("#prev").click()
     await page.waitForFunction(({frame,fps})=>{
      const v=document.querySelector("video")
      return v.paused&&!v.seeking&&Math.abs(v.currentTime*fps-frame)<.6
     },{frame:row.joins[4]-1,fps:row.fps},{timeout:6500})
    }
    await page.locator("#show").uncheck()
    await page.locator("#play").click()
    await page.waitForFunction(()=>Number(document.querySelector("#number").textContent)>26*Number(JSON.parse(document.querySelector("#evidence").textContent).at(-1).fps),null,{timeout:5500})
    await page.locator("#play").click()
    assert.equal(await page.locator("#err").textContent(),"")
   }
   const refs=await page.locator("a").evaluateAll(items=>items.map(a=>a.href))
   for(const link of refs){
    if(link.startsWith("https://"))continue
    const target=fileURLToPath(link)
    assert.ok(target.startsWith(input+path.sep))
    assert.ok((await fs.stat(target)).size>0)
   }
  }
  assert.deepEqual(network,[])
  assert.deepEqual(errors,[])
  console.log(JSON.stringify({name,version:browser.version(),playback,stats,views:manifest.items.length,checkedLinks:paths.length,network:network.length}))
 } finally {await browser.close()}
}
;(async()=>{
 for(const b of ["chromium","firefox","webkit"]){
  try {await check(b)} catch(e){console.error(b,String(e).slice(0,420));process.exitCode=1}
 }
})()
