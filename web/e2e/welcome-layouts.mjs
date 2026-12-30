import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";

const [origin, stage, dir] = process.argv.slice(2);
assert(["before", "after"].includes(stage));
await fs.mkdir(dir, {recursive:true});
const browser = await chromium.launch({channel:"chrome",args:["--disable-gpu"]});
try {
  for (const [label, width, height] of [["desktop",1440,960], ["mobile",390,844]]) {
    const page = await browser.newPage({viewport:{width,height}, reducedMotion:"reduce"});
    await page.goto(origin+"/early-access",{waitUntil:"networkidle"});
    for (const theme of ["dark","light"]) {
      if (await page.locator("html").getAttribute("data-theme")!==theme)
        await page.locator(".theme-toggle:visible").first().click();
      await page.evaluate(()=>document.fonts.ready);
      await page.waitForTimeout(420);
      await page.screenshot({path:dir+"/"+stage+"-"+label+"-"+theme+".png",fullPage:true});
      console.log(stage,label,theme,await page.locator("h1").first().innerText());
    }
    await page.close();
  }
} finally { await browser.close(); }
