import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, devices, expect, webkit } from "@playwright/test";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const evidence = resolve(repo, "docs/evidence/phase21-1");
const origin = "https://coresome.eu";
const results = [];

for (const [label, engine, viewport] of [
  ["desktop", chromium, { viewport: { width: 1440, height: 1040 } }],
  ["ios-webkit", webkit, devices["iPhone 13"]],
]) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext(viewport);
    const page = await context.newPage();
    await page.goto(origin + "/apps", { waitUntil: "domcontentloaded" });
    await page.getByRole("link", { name: /Video Generation/ }).click();
    await page.getByRole("link", { name: /Wan 2\.2 TI2V 5B/ }).click();
    await expect(page.getByText("Recommended", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "Review" })).toHaveCount(1);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    const columns = await page.locator(".apps-jobs").evaluate((grid) =>
      getComputedStyle(grid).gridTemplateColumns.split(" ").length);
    assert.equal(columns, label === "desktop" ? 3 : 2);
    await page.locator(".apps-job-visual img").evaluateAll(
      (images) => Promise.all(images.map((image) => image.decode())),
    );
    await page.evaluate(() => {
      if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
      window.scrollTo({ top: 0, behavior: "instant" });
    });
    await page.screenshot({ path: resolve(evidence, `live-apps-${label}.jpg`), type: "jpeg", fullPage: true, quality: 87 });
    const target = await page.getByRole("link", { name: "Review" }).getAttribute("href");
    assert(target.startsWith("/apps/deploy?"));
    await page.getByRole("link", { name: "Review" }).click();
    await page.waitForURL(/\/login\?next=/);
    const next = new URL(page.url()).searchParams.get("next");
    assert.equal(next, target);
    await page.goto(origin + "/docs/compute-benchmarks", { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { name: "Creator Studio vertical assembly" })).toBeVisible();
    results.push({ engine: label, version: browser.version(), layout_columns: columns, guest_review_preserved: true });
  } finally {
    await browser.close();
  }
}

writeFileSync(resolve(evidence, "public-browser.json"), JSON.stringify({
  checked_at: new Date().toISOString(), origin, results, physical_mobile_devices: false,
}, null, 2) + "\n");
