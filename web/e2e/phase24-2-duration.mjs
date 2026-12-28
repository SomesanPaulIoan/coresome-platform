// Exercise the real Studio controls with the renderer contract. No credential or workload is created.
import {chromium, expect} from "@playwright/test";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";

const root = process.env.STUDIO_ASSETS || "gateway/static";
const matrix = JSON.parse(execFileSync("python3", ["-c", `
from coresome.creator_capabilities import VIDEO_SCOPES, studio_controls
import json
print(json.dumps({s.renderer:studio_controls(s.renderer,storyboard=True,voices=[]) for s in VIDEO_SCOPES}))
`]));
if (process.env.STUDIO_MANIFEST) {
  const {renderer,controls} = JSON.parse(readFileSync(process.env.STUDIO_MANIFEST));
  assert.deepEqual(controls.native_sizes,matrix[renderer].native_sizes);
  assert.deepEqual(controls.presets,matrix[renderer].presets);
  matrix[renderer]=controls;
}
const base = "/workspace/"+"a".repeat(32)+"/";
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results=[];
try {
  for (const [renderer,caps] of Object.entries(matrix)) {
    for (const width of [390,1440]) {
      const page = await browser.newPage({viewport:{width,height:900},hasTouch:width===390});
      const errors=[], sent=[];
      page.on("pageerror",error=>errors.push(error.message));
      await page.route("**/*",route=>{
        const url=new URL(route.request().url()), path=url.pathname.slice(base.length);
        if (url.origin!=="http://localhost") return route.abort();
        const json=value=>route.fulfill({json:value});
        if (!path || /^[a-z-]+\.js$|^brand\/[a-z.-]+\.svg$/.test(path))
          return route.fulfill({path:root+"/"+(path||"application.html")});
        if (path.endsWith("/meta")) return json({kind:"comfyui",name:"Creator Studio",profile:"video",
          creator_studio:caps,selected_model_id:renderer,upstream_healthy:true,
          workflows:["text_to_video"],models:[{id:renderer,name:caps.name,state:"ready"}]});
        if (path.endsWith("/jobs") && route.request().method()==="POST") {
          sent.push(route.request().postDataJSON());
          return json({id:"test"});
        }
        return json({jobs:[],projects:[],workspaces:[],files:[],entries:[]});
      });
      await page.goto("http://localhost"+base);
      const canvas=page.locator("#creator-simple-canvas"), shots=canvas.getByRole("radio");
      await page.locator("#creator-shot-mode").click();
      await page.locator("#creator-prompt").fill("Follow a quiet shoreline.");
      const observed=[];
      for(const preset of caps.presets){
        const {frames}=caps.native_sizes.find(s=>s.size.join()===preset.native.join());
        const tile=canvas.locator("fieldset.creator-aspects button").nth(caps.presets.indexOf(preset));
        if(width===390) await tile.tap(); else await tile.click();
        await expect(shots).toHaveCount(frames.length);
        assert.deepEqual(await shots.evaluateAll(radios=>radios.map(r=>Number(r.value))),frames);
        for(const [index,length] of frames.entries()) {
          const radio=shots.nth(index);
          if(width===390) await radio.tap();
          else { await radio.focus(); await radio.press("Space"); }
          await expect(radio).toBeChecked();
          await expect(page.locator("#creator-shot-limit")).toContainText((length/caps.fps).toFixed(2)+" s selected");
          await expect(canvas.locator("select")).toHaveValue(String(length));
          if(!caps.image_required){
            const count=sent.length;
            await page.locator("#creator-generate").click();
            await expect.poll(()=>sent.length).toBe(count+1);
            const take=sent.at(-1);
            assert.deepEqual([take.aspect,take.width,take.height,take.length],[preset.id,...preset.native,length]);
          }
        }
        observed.push([preset.id,...preset.native,frames]);
      }
      // Delivery sizes are not native canvases. Changing dimensions must clear
      // stale selections, even between two canvases with different alignment.
      await canvas.getByRole("button",{name:/Custom/}).click();
      const inputs=canvas.getByRole("spinbutton");
      await inputs.nth(0).fill("832");
      await inputs.nth(1).fill("468");
      await expect(shots).toHaveCount(0);
      await expect(canvas.locator("select option")).toHaveCount(0);
      await expect(page.locator("#creator-shot-limit")).toContainText("Choose a tested canvas");
      const count=sent.length;
      await page.locator("#creator-generate").click();
      assert.equal(sent.length,count);
      const custom=[];
      for (const {size,frames} of caps.native_sizes) {
        await inputs.nth(0).fill(String(size[0]));
        await inputs.nth(1).fill(String(size[1]));
        assert(await inputs.evaluateAll(nodes=>nodes.every(el=>el.checkValidity())));
        await expect(shots).toHaveCount(frames.length);
        assert.deepEqual(await shots.evaluateAll(radios=>radios.map(r=>Number(r.value))),frames);
        await shots.last().check();
        await expect(canvas.locator("select")).toHaveValue(String(frames.at(-1)));
        custom.push([size,frames]);
      }
      await page.locator("#creator-simple-mode").click();
      await expect(shots).toHaveCount(0);
      await expect(canvas.locator("select")).toBeVisible();
      await page.locator("#creator-shot-mode").click();
      await expect(shots.filter({visible:true}).first()).toBeVisible();
      assert.deepEqual(errors,[]);
      results.push({renderer,width,observed,custom,cropped_size_rejected:true,submitted_to_interceptor:sent.length});
      await page.close();
    }
  }
} finally { await browser.close(); }
console.log(JSON.stringify(results,null,2));
