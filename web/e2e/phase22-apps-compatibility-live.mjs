import assert from "node:assert/strict";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium, devices, expect, webkit } from "@playwright/test";

const origin = process.env.CORESOME_APPS_ORIGIN ?? "https://coresome.eu";
const evidence = resolve(process.env.CORESOME_APPS_TEST_OUTPUT ?? "/tmp/coresome-apps-compatibility-live");
const qwen = "/apps/llm/vllm-qwen3-14b-awq";
const flux = "/apps/image/comfyui-image-flux2-klein-4b";
mkdirSync(evidence, { recursive: true });
const runs = [];

for (const [label, engine, viewport, theme] of [
  ["desktop", chromium, { viewport: { width: 1440, height: 1000 } }, "light"],
  ["laptop", chromium, { viewport: { width: 1140, height: 900 } }, "dark"],
  ["tablet", chromium, { viewport: { width: 820, height: 1024 } }, "light"],
  ["mobile", webkit, devices["iPhone 13"], "dark"],
]) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext({ ...viewport, colorScheme: theme });
    await context.addInitScript((value) => localStorage.setItem("coresome-theme-preference", value), theme);
    if (process.env.CORESOME_AXE_PATH) await context.addInitScript({ path: process.env.CORESOME_AXE_PATH });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(origin + qwen);
    await expect(page.getByRole("heading", { name: "Choose a setup" })).toBeVisible({ timeout: 20000 });
    const hardware = page.locator(".apps-hardware");
    assert.ok(await hardware.count() >= 4);
    await expect(page.getByLabel("Sort by")).toBeVisible();
    await page.getByText("Why some hardware is unsupported", { exact: true }).click();
    await expect(page.getByText("Qualification required", { exact: true }).first()).toBeVisible();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const accessibility = process.env.CORESOME_AXE_PATH ? await page.evaluate(async () => {
      const { violations } = await window.axe.run({
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
      });
      return violations.map(({ id, nodes }) => ({ id, targets: nodes.map((entry) => entry.target) }));
    }) : null;
    if (accessibility) assert.deepEqual(accessibility, []);
    await page.screenshot({ path: resolve(evidence, `live-compatibility-${label}-${theme}.jpg`), type: "jpeg" });
    const displayedGroups = await hardware.count();
    await page.goto(origin + flux);
    await expect(page.getByRole("heading", { name: "1 × RTX 4080", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "1 × RTX 4080 SUPER", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "1 × RTX 5080", exact: true })).toBeVisible();
    await page.getByLabel("Sort by").selectOption("price");
    await expect(hardware.first().getByRole("heading")).toHaveText("1 × RTX 4080");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    const reviewed = hardware.filter({has:page.getByRole("heading",{name:"1 × RTX 4080",exact:true})}).getByRole("radio");
    let adaSignedQuote = false;
    if (await reviewed.isEnabled()) {
      const quote = page.waitForResponse((response) => response.url().includes("/public/pricing/quote?"));
      await reviewed.check(); await page.getByRole("link",{name:"Continue to deployment"}).click();
      const data = await (await quote).json();
      assert.equal(data.gpu_model, "NVIDIA GeForce RTX 4080");
      assert.equal(data.totals.per_hour_usd, 0.18);
      assert.ok(data.quote_signature);
      adaSignedQuote = true;
    }
    if (label === "desktop") {
      await page.goto(origin + "/apps/training/finetune-qwen3-0.6b-pytorch");
      const ada = hardware.filter({ hasText: /46\.48 training tokens\/s/ });
      const blackwell = hardware.filter({ hasText: /62\.5 training tokens\/s/ });
      await expect(ada).toBeVisible({ timeout: 20000 });
      await expect(blackwell).toBeVisible();
      await expect(ada.getByRole("heading")).toHaveText("1 × RTX 4080 SUPER");
      await expect(blackwell.getByRole("heading")).toHaveText("1 × RTX 5080");
      await page.screenshot({ path: resolve(evidence, "live-terminal-training.jpg"), type: "jpeg" });
      const quote = page.waitForResponse((response) => response.url().includes("/public/pricing/quote?"));
      await ada.getByRole("radio").check(); await page.getByRole("link",{name:"Continue to deployment"}).click();
      const offer = await (await quote).json();
      assert.equal(offer.totals.per_hour_usd, 0.20);
      assert.ok(offer.quote_signature);
    }
    assert.deepEqual(errors, []);
    runs.push({ label, theme, browser: browser.version(), displayedGroups,
                verifiedAccessibility: accessibility?.length === 0, adaSignedQuote });
  } finally {
    await browser.close();
  }
}
writeFileSync(resolve(evidence, "live-browser.json"), JSON.stringify({ fixture: false, physicalPhones: false, runs }, null, 2) + "\n");
