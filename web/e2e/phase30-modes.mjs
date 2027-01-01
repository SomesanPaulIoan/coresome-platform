import {chromium, firefox, webkit, expect} from "@playwright/test";
import assert from "node:assert/strict";
import {join} from "node:path";

const [port,dir,id]=process.argv.slice(2);
const env={...process.env,LIBGL_ALWAYS_SOFTWARE:"1",CUDA_VISIBLE_DEVICES:"",MOZ_WEBRENDER:"0",WEBKIT_DISABLE_DMABUF_RENDERER:"1"};
for(const [name,engine,opts,width] of [
  ["chrome",chromium,{channel:"chrome",args:["--disable-gpu"]},1440],
  ["firefox",firefox,{},1280],
  ["webkit",webkit,{executablePath:process.env.REVIEW_WEBKIT},390],
]){
  const browser=await engine.launch({env,...opts});
  const page=await browser.newPage({viewport:{width,height:width<600?844:960}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(11000);
  try{
    await page.addInitScript(({id,width})=>{
      sessionStorage.setItem("creator:/app:project",id);
      localStorage.setItem("coresome-theme-preference",width===1440?"dark":"light");
    },{id,width});
    await page.goto("http://127.0.0.1:"+port+"/app/");
    const panel=page.locator(".cut-generate");
    const mode=panel.getByLabel("Render mode",{exact:true});
    await expect(mode).toBeHidden();
    await panel.getByLabel("Creation",{exact:true}).selectOption("image");
    await panel.getByRole("button",{name:"Saved images"}).click();
    await panel.locator(".creator-reference select").last().selectOption({index:1});
    await expect(panel.getByRole("button",{name:"Replace",exact:true})).toBeVisible();
    await panel.getByLabel("Prompt",{exact:true}).fill("Three friends walking on the beach");
    for(const [key,title,rate] of [["masterpiece","Masterpiece",15],["swift","Fast Full HD",24]]){
      await mode.selectOption(key);
      const submit=panel.getByRole("button",{name:"Generate "+title,exact:true});
      await expect(submit).toBeEnabled();
      await expect(panel).toContainText(rate+" fps native → 30 fps interpolated");
      await expect(panel).toContainText("$1.234");
      await expect(panel.getByLabel("Native duration")).toBeHidden();
      await submit.scrollIntoViewIfNeeded();
      await page.screenshot({path:join(dir,name+"-"+key+".png"),animations:"disabled"});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth)<=width);
      const ack=page.waitForResponse(r=>r.url().endsWith("/api/creator/jobs")&&r.request().method()==="POST");
      page.once("dialog",d=>d.accept());
      await submit.click();
      const response=await ack;
      assert.equal(response.status(),202);
      const data=await response.json();
      assert.equal(data.settings.clip_mode,key);
      assert.equal(data.settings.clip_profile.native_fps,rate);
      assert.equal(data.settings.fps,30);
      assert.equal(data.settings.length,450);
    }
    await mode.selectOption("");
    await expect(panel.getByLabel("Native duration")).toBeVisible();
    await expect(panel.getByRole("button",{name:"Animate image",exact:true})).toBeEnabled();
    assert.deepEqual(errors,[]);
    console.log(name,width,"both private requests queued, standard restored");
  } catch(e){
    await page.screenshot({path:join(dir,name+"-error.png")});
    console.log(errors);
    throw e;
  } finally {await browser.close();}
}
