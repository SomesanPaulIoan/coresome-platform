// Operator-assisted, read-only production check. Use a fresh test deployment.
// No browser state is imported or exported. The operator owns login, MFA,
// signed quote approval and instance lifecycle. This probe never submits a job.
import {chromium,expect} from "@playwright/test";
import {setTimeout as wait} from "node:timers/promises";
import assert from "node:assert/strict";

if (!process.argv.includes("--operator")) throw Error("Run with --operator in an attended graphical session.");
const browser=await chromium.launch({channel:"chrome",headless:false});
try {
  const session=await browser.newContext({acceptDownloads:false});
  const dashboard=await session.newPage();
  console.error("Sign in normally with the dedicated test account. Open its four-4090 Studio workspace within ten minutes.");
  await dashboard.goto("https://coresome.eu/login");
  const until=Date.now()+600000;
  let page;
  while(Date.now()<until && !page) {
    page=session.pages().find(tab=>{
      const url=new URL(tab.url());
      return url.origin==="https://jupyter.coresome.eu" && /^\/workspace\/[0-9a-f]{32}\/?$/.test(url.pathname);
    });
    if(!page) await wait(500);
  }
  assert(page);
  await page.locator("#creator-shot-mode").waitFor({timeout:30000});
  const caps=await page.evaluate(async()=>{
    const result=await fetch(location.pathname.replace(/\/$/,"")+"/api/meta",{credentials:"same-origin",cache:"no-store"});
    if(!result.ok) throw Error("Access denied");
    const {selected_model_id, creator_studio}=await result.json();
    return {renderer:selected_model_id,sizes:creator_studio.native_sizes,fps:creator_studio.fps};
  });
  assert.equal(caps.renderer,"wan22-t2v-a14b-fp8");
  assert.equal(caps.fps,16);
  await page.locator("#creator-shot-mode").click();
  const canvas=page.locator("#creator-simple-canvas");
  const observed=[];
  for(const [name,size,expected] of [[/16:9 Landscape/i,[832,480],[49,81,121]],[/16:9 HD/i,[1280,720],[49]]]){
    await canvas.getByRole("button",{name}).click();
    const available=caps.sizes.find(s=>s.size.join()===size.join()).frames;
    assert.deepEqual(available,expected);
    const choices=canvas.getByRole("radio");
    assert.deepEqual(await choices.evaluateAll(nodes=>nodes.map(el=>Number(el.value))),expected);
    for(const [i,count] of expected.entries()){
      await choices.nth(i).check();
      await expect(page.locator("#creator-shot-limit")).toContainText((count/16).toFixed(2)+" s selected");
      await expect(canvas.locator("select")).toHaveValue(String(count));
    }
    observed.push({size,frames:expected});
  }
  console.log(JSON.stringify({signed_in_https:true,renderer:caps.renderer,observed,jobs_submitted:0}));
} catch {
  // Avoid Playwright exception dumps containing workspace locations or session details.
  console.error("Signed-in verification incomplete. Check the test session and installed renderer.");
  process.exitCode=1;
} finally { await browser.close(); }
