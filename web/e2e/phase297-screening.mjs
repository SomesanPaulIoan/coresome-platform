import { chromium, expect } from "@playwright/test";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const folder = process.argv[2];
if (!folder) throw new Error("Supply the extracted review directory");
const browser = await chromium.launch({channel: "chrome", args: ["--disable-gpu"]});
const errors = [];
try {
  const page = await browser.newPage({viewport: {width: 1440, height: 940}});
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", event => { if (event.type() === "error") errors.push(event.text()); });
  await page.goto(pathToFileURL(resolve(folder, "index.html")).href);
  await page.waitForFunction(() => Array.from(document.querySelectorAll("video")).every(v => v.readyState >= 1 || v.error));
  const videos = page.locator("video");
  await expect(videos).toHaveCount(44);
  expect(await videos.evaluateAll(rows => rows.some(v => v.error))).toBe(false);

  const card = page.locator("article").filter({has: page.getByRole("button")}).first();
  const button = card.getByRole("button");
  const players = card.locator("video");
  await expect(players).toHaveCount(3);
  for (const start of [0, 2.5]) {
    if (start) {
      await card.getByRole("slider").evaluate((slider, t) => {
        slider.value = t;
        slider.dispatchEvent(new Event("input"));
      }, start);
      await expect.poll(() => players.evaluateAll((rows, t) =>
        rows.every(v => !v.seeking && Math.abs(v.currentTime - t) < .01), start)).toBe(true);
    }
    await button.click();
    await expect(button).toHaveText("Pause");
    await page.waitForTimeout(650);
    const times = await players.evaluateAll(rows => rows.map(v => v.currentTime));
    expect(Math.max(...times) - Math.min(...times)).toBeLessThan(.14);
    expect(Math.min(...times)).toBeGreaterThan(start + .05);
    await button.click();
    expect(await players.evaluateAll(rows => rows.every(v => v.paused))).toBe(true);
  }
  for (const width of [1440, 390]) {
    await page.setViewportSize({width, height: 900});
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  expect(errors).toEqual([]);
  console.log("Verified private screening, linked media, shared seek and layout");
} finally {
  await browser.close();
}
