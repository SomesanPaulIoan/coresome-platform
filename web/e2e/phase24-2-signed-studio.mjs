// Operator-assisted, read-only production check. Use a fresh test deployment.
// No browser state is imported or exported. The operator owns login, MFA,
// signed quote approval and instance lifecycle. This probe never submits a job.
import {chromium,expect} from "@playwright/test";
import {setTimeout as wait} from "node:timers/promises";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

if (!process.argv.includes("--operator")) throw Error("Run with --operator in an attended graphical session.");
const expected=JSON.parse(execFileSync("python3",["-c",`
from coresome.creator_capabilities import VIDEO_SCOPES, capability
import json
print(json.dumps({s.renderer:capability(s.renderer,studio=True) for s in VIDEO_SCOPES}))
`],{cwd:fileURLToPath(new URL("../../",import.meta.url))}));
const browser=await chromium.launch({channel:"chrome",headless:false});
try {
  const session=await browser.newContext({acceptDownloads:false});
  const dashboard=await session.newPage();
  console.error("Sign in normally with the dedicated test account. Open its new video Studio workspace within ten minutes.");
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
    return {renderer:selected_model_id,sizes:creator_studio.native_sizes,presets:creator_studio.presets,fps:creator_studio.fps};
  });
  assert(Object.hasOwn(expected,caps.renderer));
  const profile=expected[caps.renderer];
  assert.equal(caps.fps,profile.fps);
  assert.deepEqual(caps.sizes,profile.native_sizes);
  assert.deepEqual(caps.presets,profile.presets);
  await page.locator("#creator-shot-mode").click();
  const canvas=page.locator("#creator-simple-canvas");
  const observed=[];
  for(const {id,native:size} of profile.presets){
    const tile=canvas.locator("fieldset.creator-aspects button").filter({has:page.getByText(id,{exact:true})});
    await tile.click();
    const available=profile.native_sizes.find(s=>s.size.join()===size.join()).frames;
    const choices=canvas.getByRole("radio");
    assert.deepEqual(await choices.evaluateAll(nodes=>nodes.map(el=>Number(el.value))),available);
    for(const [i,count] of available.entries()){
      await choices.nth(i).check();
      await expect(page.locator("#creator-shot-limit")).toContainText((count/caps.fps).toFixed(2)+" s selected");
      await expect(canvas.locator("select")).toHaveValue(String(count));
    }
    observed.push({size,frames:available});
  }
  console.log(JSON.stringify({signed_in_https:true,renderer:caps.renderer,observed,jobs_submitted:0}));
} catch {
  // Avoid Playwright exception dumps containing workspace locations or session details.
  console.error("Signed-in verification incomplete. Check the test session and installed renderer.");
  process.exitCode=1;
} finally { await browser.close(); }
