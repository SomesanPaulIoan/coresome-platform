// Isolated real HTTP queue, no inference. Use only with scripts/phase25_4/preview.py.
import {chromium,firefox,webkit,expect} from "@playwright/test";
import {join} from "node:path";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const [port,out,engine="chrome",prior]=process.argv.slice(2);
assert(/^\d+$/.test(port));
const browser=await ({chrome:chromium,firefox,webkit})[engine].launch(engine==="chrome"?{channel:"chrome",args:["--disable-gpu"]}:{});
try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const failures=[];
  page.on("pageerror",e=>failures.push(e.message));
  page.setDefaultTimeout(7500);
  if(prior)for(const file of ["application.html","creator-editor.js","creator-studio.js"]){
    await page.route("**/app/"+(file==="application.html"?"":file),r=>r.fulfill({body:readFileSync(join(prior,file)),contentType:file.endsWith(".js")?"text/javascript":"text/html"}));
  }
  await page.goto("http://127.0.0.1:"+port+"/app/");
  const left=page.locator(".cut-left");
  const button=(pane,name)=>pane.getByRole("button",{name,exact:true});
  const select=name=>left.getByRole("combobox",{name,exact:true});
  const save=async key=>{await page.waitForTimeout(300);await page.screenshot({path:join(out,key+".png")});};
  const old=!!prior;
  await page.locator(".cut-nav").waitFor();
  if(!old)await select("Creation").selectOption("image");
  await select("Generation model").selectOption("wan22-i2v-a14b-fp8");
  await page.locator(".grip-left").press("Home");
  await save(old?"prior-uploader":engine+"-narrow");
  if(!old){
    for(const [width,height] of [[1440,1000],[1280,800],[820,1040],[390,844]]){
      await page.setViewportSize({width,height});
      if(width===1280)await page.locator(".grip-left").press("End");
      const bounds=await left.evaluate(el=>[el.clientWidth,el.scrollWidth,el.querySelector("figcaption").clientWidth,
        document.documentElement.scrollWidth]);
      assert(bounds[0]>=bounds[1]-1&&bounds[2]>125&&bounds[3]<=width,JSON.stringify(bounds));
      await expect(button(left,"Upload image")).toBeVisible();
      await save(engine+"-upload-"+width);
    }
    await page.setViewportSize({width:1440,height:1080});
    await page.locator(".grip-left").press("Enter");
  }
  await button(page.locator(".cut-nav"),"Media").click();
  await button(left,"Add to timeline").first().click();
  await expect(page.locator("#creator-save-state")).toHaveText("Saved");
  await button(page.locator(".cut-monitor"),old?"Generate next scene":"Continue this shot").click();
  if(old){
    await expect(select("Generation model")).toHaveValue(/t2v-a14b/);
    await save("prior-mismatch");
  }else{
    await expect(select("Creation")).toHaveValue("next");
    await expect(select("Generation model")).toHaveValue("wan22-i2v-a14b-fp8");
    assert(!(await select("Generation model").innerText()).includes("T2V-A14B"));
    await expect(left.locator(".cut-source small")).toContainText("Frame 49");
    await expect(left.locator(".cut-adapt")).toContainText("1280 × 720");
    const expand=button(left,"Preview reference frame");
    await expand.click();
    await expect(page.getByRole("dialog")).toContainText("Frame 49 of 49");
    await page.keyboard.press("Escape");
    await expect(expand).toBeFocused();
    await left.getByLabel("Prompt",{exact:true}).fill("Continue smoothly over the ridge.");
    const confirm=left.getByLabel("Fit entire frame");
    await confirm.scrollIntoViewIfNeeded();
    await save(engine+"-conversion");
    const go=button(left,"Generate continuation");
    let requests=0;
    page.on("request",r=>{if(r.method()==="POST"&&r.url().endsWith("/jobs"))requests++;});
    await go.click();
    await expect(page.locator("#message")).toContainText("Confirm Fit entire frame");
    assert.equal(requests,0);
    await expect(left.getByLabel("Prompt",{exact:true})).toHaveValue("Continue smoothly over the ridge.");
    await select("Reference frame").selectOption("first");
    await expect(left.locator(".cut-source small")).toContainText("Frame 1 ·");
    await select("Reference frame").selectOption("last");
    await expect(left.locator(".cut-source small")).toContainText("Frame 49");
    await confirm.check();
    const [answer]=await Promise.all([page.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/jobs")),go.click()]);
    assert(answer.ok(),await answer.text());
    const job=await answer.json();
    assert.equal(job.settings.handoff.index,48);
    assert(job.settings.conditioning_required&&job.settings.handoff.converted&&job.settings.continue_from&&job.settings.after);
    assert.equal(requests,1);
    const replay=process.env.STUDIO_REPLAY_HANDOFF==="1";
    if(replay){
      const finish=async count=>{
        const response=await page.request.post("http://127.0.0.1:"+port+"/fixture/finish");
        assert(response.ok());
        await expect(page.locator('[data-track="video"] [data-clip]')).toHaveCount(count,{timeout:15000});
        await expect(select("Creation")).toHaveValue("next");
        await expect(select("Generation model")).toHaveValue("wan22-i2v-a14b-fp8");
      };
      await finish(2);
      await expect(left.locator(".cut-source small")).toContainText("832×468");
      await expect(left.locator(".cut-adapt")).toBeHidden();
      const prompt=left.getByLabel("Prompt",{exact:true});
      await expect(prompt).toHaveValue("");
      assert.equal(requests,1);
      await prompt.fill("Continue toward the light.");
      const [again]=await Promise.all([page.waitForResponse(r=>r.request().method()==="POST"&&r.url().endsWith("/jobs")),go.click()]);
      assert.equal((await again.json()).settings.continue_from,job.id);
      await prompt.fill("A new draft while the previous job runs.");
      await finish(3);
      await expect(prompt).toHaveValue("A new draft while the previous job runs.");
      assert.equal(requests,2);
    }
    console.log(JSON.stringify({engine,version:browser.version(),handoff:job.settings.handoff,renderer:job.settings.renderer,replay,errors:failures}));
  }
  assert.deepEqual(failures,[]);
}finally{await browser.close();}
