// Test only the extracted local artifact. No production host or API requests.
const pw=require("../../web/node_modules/playwright");
const assert=require("node:assert/strict");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const root=path.resolve(process.argv[2]);
const count=Number(process.argv[3]);
async function check(browserName,width,scheme){
  const options={headless:true,env:{...process.env,LIBGL_ALWAYS_SOFTWARE:"1",CUDA_VISIBLE_DEVICES:"",MOZ_WEBRENDER:"0",WEBKIT_DISABLE_DMABUF_RENDERER:"1"}};
  if(browserName==="chromium"){options.channel="chrome";options.args=["--disable-gpu"]}
  if(browserName==="webkit"&&process.env.REVIEW_WEBKIT)options.executablePath=process.env.REVIEW_WEBKIT;
  const browser=await pw[browserName].launch(options);
  try{
    const context=await browser.newContext({viewport:{width,height:860},colorScheme:scheme});
    const requests=[],errors=[];
    await context.route(/^https?:/i,route=>{requests.push(route.request().url());return route.abort()});
    const page=await context.newPage();
    page.on("pageerror",error=>errors.push(error.message));
    await page.goto(pathToFileURL(path.join(root,"index.html")).href);
    assert.deepEqual(errors,[]);
    const movie=page.locator("#movie");
    assert.equal(await movie.locator("option").count(),count);
    for(let i=0;i<count;i++){
      await movie.selectOption({index:i});
      await page.waitForFunction(()=>{const v=document.querySelector("video");return v.readyState>=1&&v.videoWidth>0&&v.currentSrc===document.getElementById("open").href},null,{timeout:15500});
      if(!i||i===count-1||i===2){
        await page.locator("video").evaluate(v=>v.play());
        await page.waitForFunction(()=>document.querySelector("video").currentTime>.08);
      }
    }
    await page.locator("#prev").click();
    assert.equal(await movie.evaluate(v=>v.selectedIndex),count-2);
    await page.locator("#rate").selectOption(".5");
    assert.equal(await page.locator("video").evaluate(v=>v.playbackRate),.5);
    const select=id=>page.locator("#"+id);
    const names=id=>select(id).locator("option").allTextContents();
    assert.deepEqual(await names("tier"),["Essential","Pro"]);
    let cells=0;
    for(const tier of ["Essential","Pro"]){
      await select("tier").selectOption(tier);
      let expected;
      const devices=await names("device");
      assert.equal(devices.length,tier==="Pro"?3:2);
      for(const device of devices){
        await select("device").selectOption(device);
        const catalog=[];
        for(const model of await names("model")){
          await select("model").selectOption(model);
          for(const preset of await names("preset")){
            await select("preset").selectOption(preset);
            assert.match(await select("summary").textContent(),/Țintă de calificare/);
            assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
            catalog.push([model,preset]);
            cells++;
          }
        }
        if(expected)assert.deepEqual(catalog,expected);
        expected=catalog;
      }
    }
    assert.equal(cells,23);
    assert.deepEqual(errors,[]);
    assert.deepEqual(requests,[]);
    console.log(JSON.stringify({browserName,version:browser.version(),width,scheme,cells,media:count,network:requests.length}));
  }finally{await browser.close()}
}
(async()=>{for(const opts of [["chromium",1400,"dark"],["firefox",1100,"light"],["webkit",390,"dark"]])await check(...opts)})().catch(err=>{console.error(err);process.exitCode=1});
