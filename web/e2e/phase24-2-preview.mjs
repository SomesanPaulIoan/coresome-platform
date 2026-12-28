// Anonymous Apps journeys only. No account, write, rental, tracking or third-party request.
import {chromium, expect} from "@playwright/test";
import {preview} from "vite";
import {resolve} from "node:path";
import {readFileSync} from "node:fs";
const production = process.env.PUBLIC_LIVE === "1";
const server = production ? null : await preview({root:resolve("web"),configFile:false,
  preview:{host:"127.0.0.1",port:4266,strictPort:true}});
const origin = production ? "https://coresome.eu" : "http://127.0.0.1:4266";
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
const results=[];
try {
 for(const mode of ["normal","reduced","saveData","failed"]) {
  const mobile=mode==="saveData";
  const page=await browser.newPage({viewport:{width:mobile?390:1440,height:mobile?844:920},hasTouch:mobile,
    reducedMotion:mode==="reduced"?"reduce":"no-preference",colorScheme:mobile?"dark":"light"});
  const errors=[], clips=[];
  let review;
  const capture = production && process.env.PUBLIC_SCREENSHOTS && (mobile || mode==="normal");
  if(capture) await page.addInitScript(theme=>localStorage.setItem("coresome-theme-preference",theme),mobile?"dark":"light");
  page.on("pageerror",e=>errors.push(e.message));
  if(mobile) await page.addInitScript(()=>Object.defineProperty(navigator.connection,"saveData",{value:true}));
  await page.route("**/*",route=>{
    const req=route.request(), url=new URL(req.url()), path=url.pathname;
    if(req.method()!=="GET"||url.origin!==origin) return route.abort();
    if(path.endsWith(".mp4")){
      clips.push(path);
      if(mode==="failed") return route.fulfill({status:404});
    }
    if(path.startsWith("/api/")){
      if(!["/api/v1/auth/session","/api/v1/public/models","/api/v1/public/apps"].includes(path)
         && !(production && path==="/api/v1/public/pricing/quote"))return route.abort();
      if(!production) return route.fulfill({json:path.endsWith("session")?{authenticated:false}:
        JSON.parse(readFileSync(resolve(process.env.PUBLIC_CACHE,encodeURIComponent(path))))});
    }
    return route.continue();
  });
  await page.goto(origin+"/apps");
  const hero=page.locator(".motion-showcase");
  await expect(hero).toBeVisible();
  await hero.scrollIntoViewIfNeeded();
  await expect(hero.locator("img")).toHaveJSProperty("naturalWidth",832);
  await expect(page.locator('.discovery a[href="/apps/image"] video')).toHaveCount(0);
  const player=hero.locator("video"),button=hero.getByRole("button");
  if(mode==="failed"){
    await expect(player).toHaveCount(0);
    await expect(hero.getByRole("link")).toBeVisible();
  } else {
    if(mode!=="normal"){
      await page.waitForTimeout(500);
      expect(clips).toHaveLength(0);
      if(mobile) await button.tap(); else await button.press("Enter");
    }
    await expect(button).toHaveAccessibleName("Pause video preview",{timeout:15000});
    for(const [key,value] of Object.entries({muted:true,loop:true,playsInline:true,controls:false,paused:false}))
      await expect(player).toHaveJSProperty(key,value);
    await expect.poll(()=>player.evaluate(v=>v.currentTime)).toBeGreaterThan(.1);
    if(capture) {
      await expect(hero).not.toContainText("Checking live offers",{timeout:15000});
      await page.screenshot({path:resolve(process.env.PUBLIC_SCREENSHOTS,`apps-${page.viewportSize().width}.jpg`),quality:92});
    }
    await page.evaluate(()=>{ document.body.style.paddingBottom="2400px";window.scrollTo(0,document.body.scrollHeight); });
    await expect(player).toHaveJSProperty("paused",true);
    await page.evaluate(()=>document.body.style.removeProperty("padding-bottom"));
    await hero.scrollIntoViewIfNeeded();
    if(mode==="normal"){
      await expect(button).toHaveAccessibleName("Pause video preview");
      await button.press("Space");
      await expect(player).toHaveJSProperty("paused",true);
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.emulateMedia({reducedMotion:"no-preference"});
    }
    await page.waitForTimeout(450);
    await expect(player).toHaveJSProperty("paused",true);
    await hero.getByRole("link").click();
    const samples=page.locator(".sample video");
    await expect(samples).toHaveCount(3);
    const first=samples.first();
    if(mobile) await first.locator("..").getByRole("button").tap();
    else {
      await first.hover();
      await page.waitForTimeout(600);
      if(mode==="reduced"){
        await expect(first).toHaveJSProperty("paused",true);
        await first.locator("..").getByRole("button").press("Enter");
      }
    }
    await expect(first).toHaveJSProperty("paused",false);
    await expect(first).toHaveJSProperty("muted",true);
    await expect(samples.nth(1)).toHaveJSProperty("paused",true);
    if(capture) {
      await expect.poll(()=>first.evaluate(v=>v.currentTime)).toBeGreaterThan(.1);
      await page.screenshot({path:resolve(process.env.PUBLIC_SCREENSHOTS,`models-${page.viewportSize().width}.jpg`),quality:92});
    }
    if(mode==="normal"){
      await page.mouse.move(0,0);
      await expect(first).toHaveJSProperty("paused",true);
    }
    if(production && (mobile || mode==="normal")) {
      const model=page.locator('a[href="/apps/video/comfyui-video-wan22-t2v-a14b-fp8"]').first();
      await model.click();
      const setup=page.locator(".compare-row").filter({hasText:"4 × RTX 4090"});
      const radio=setup.getByRole("radio");
      await expect(radio).toBeVisible();
      if(await radio.isEnabled()){
        await radio.check();
        await expect(radio).toBeChecked();
        if(capture) await page.screenshot({path:resolve(process.env.PUBLIC_SCREENSHOTS,`hardware-${page.viewportSize().width}.jpg`),quality:92,fullPage:true});
        await page.getByRole("link",{name:/Continue to deployment/}).click();
        await expect(page.locator(".review-summary h3")).toHaveText("4 × RTX 4090");
        await expect(page.getByRole("link",{name:/Sign in to deploy/})).toBeVisible({timeout:15000});
        const price=await page.locator(".apps-review-price strong").innerText();
        expect(price).toMatch(/1\.40+\/hr/);
        if(capture) await page.screenshot({path:resolve(process.env.PUBLIC_SCREENSHOTS,`review-${page.viewportSize().width}.jpg`),quality:92,fullPage:true});
        review={selected:"4 × RTX 4090",price,signInRequired:true};
      } else {
        review={available:false};
      }
    }
  }
  expect(errors).toEqual([]);
  results.push({mode,origin,width:page.viewportSize().width,review,clips:[...new Set(clips)]});
  await page.close();
 }
} finally { await browser.close();server?.httpServer.close(); }
console.log(JSON.stringify(results,null,2));
