import assert from "node:assert/strict";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium, devices, expect as baseExpect, webkit } from "@playwright/test";

const expect = baseExpect.configure({ timeout: 20000 });

const origin = process.env.CORESOME_APPS_ORIGIN || "https://coresome.eu";
const evidence = process.env.CORESOME_APPS_TEST_OUTPUT;
assert(evidence, "Set CORESOME_APPS_TEST_OUTPUT to a fresh evidence directory.");
mkdirSync(evidence, { recursive: true });

async function open(page, path) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      return await page.goto(origin + path, { waitUntil: "domcontentloaded" });
    } catch (error) {
      if (attempt === 2 || !/ERR_NAME_NOT_RESOLVED|Could not resolve host|Error resolving|domain name/i.test(error.message)) throw error;
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
  }
}

const results = [];
for (const [label, engine, viewport] of [
  ["desktop-chromium", chromium, { viewport: { width: 1440, height: 1040 } }],
  ["android-chromium", chromium, devices["Pixel 7"]],
  ["ios-webkit", webkit, devices["iPhone 13"]],
]) {
  const browser = await engine.launch();
  try {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ ...viewport, colorScheme: theme });
      try {
        await context.addInitScript((value) => localStorage.setItem("coresome-theme-preference", value), theme);
        if (process.env.CORESOME_AXE_PATH) await context.addInitScript({ path: process.env.CORESOME_AXE_PATH });
        const page = await context.newPage();
        const errors = [];
        page.on("pageerror", (error) => errors.push(error.message));
        page.on("response", (response) => {
          if (response.status() >= 500 && new URL(response.url()).origin === origin) {
            process.stderr.write(`${label} ${theme} HTTP ${response.status()} ${new URL(response.url()).pathname}\n`);
          }
        });
        await open(page, "/");
        if (viewport.isMobile) await page.getByRole("button", { name: "Open navigation" }).click();
        await page.getByRole("link", { name: "Apps", exact: true }).filter({ visible: true }).first().click();
        await expect(page).toHaveURL(origin + "/apps");
        const apps = page.getByRole("navigation", { name: "Applications" });
        const videoCategory = apps.getByRole("link", { name: /Video Generation/ });
        const appsError = page.getByRole("heading", { name: "Applications unavailable" });
        await expect(videoCategory.or(appsError)).toBeVisible();
        if (await appsError.isVisible()) await page.getByRole("main").getByRole("button", { name: "Retry" }).click();
        await expect(videoCategory).toBeVisible();
        await expect(page.getByRole("link", { name: "Review deployment" })).toHaveCount(0);

        await videoCategory.click();
        await expect(page).toHaveURL(origin + "/apps/video");
        await expect(page.getByRole("heading", { name: "Video Generation models" })).toBeVisible();
        await expect(page.getByRole("heading", { name: "Choose a setup" })).toHaveCount(0);
        await expect(page.getByRole("link", { name: "Review deployment" })).toHaveCount(0);
        await expect(page.getByRole("link", { name: "Choose model: Wan 2.2 TI2V 5B" })).toBeVisible();
        await expect(page.getByRole("link", { name: "Choose model: Wan 2.2 T2V-A14B FP8" })).toBeVisible();
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
        const appliedTheme = await page.locator("html").getAttribute("data-theme");
        assert.equal(appliedTheme, theme);
        const accessibility = process.env.CORESOME_AXE_PATH ? await page.evaluate(async () => {
          const result = await window.axe.run({
            runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
          });
          return result.violations.map(({ id, impact, nodes }) => ({ id, impact, nodes: nodes.map((entry) => entry.target) }));
        }) : null;
        await page.screenshot({ path: resolve(evidence, `live-models-${label}-${theme}.jpg`), fullPage: true, type: "jpeg" });

        await page.getByRole("link", { name: "Choose model: Wan 2.2 T2V-A14B FP8" }).click();
        await expect(page).toHaveURL(origin + "/apps/video/comfyui-video-wan22-t2v-a14b-fp8");
        await expect(page.getByRole("heading", { name: "Choose a setup" })).toBeVisible();
        const recommended = page.locator(".apps-preferred");
        await expect(recommended.getByText("Recommended", { exact: true })).toBeVisible();
        await expect(recommended.getByRole("heading", { name: "4 × RTX 4090" })).toBeVisible();
        await expect(page.getByRole("link", { name: "Review deployment" })).toHaveCount(1);
        await page.screenshot({ path: resolve(evidence, `live-setup-${label}-${theme}.jpg`), fullPage: true, type: "jpeg" });

        const target = await page.getByRole("link", { name: "Review deployment" }).getAttribute("href");
        assert(target?.startsWith("/apps/deploy?"));
        await page.getByRole("link", { name: "Review deployment" }).click();
        await expect(page).toHaveURL(origin + target);
        await expect(page.getByRole("heading", { name: "Review application deployment" })).toBeVisible();
        await expect(page.getByText("32", { exact: true })).toBeVisible();
        await expect(page.getByText("80 GiB", { exact: true })).toBeVisible();
        await expect(page.getByText("Included SSD")).toBeVisible();
        await expect(page.getByRole("link", { name: "Sign in to deploy" })).toBeVisible();
        const reviewPrice = await page.locator(".apps-review-price > strong").textContent();
        assert.match(reviewPrice || "", /\$[\d.]+\/hr/);
        await page.getByRole("link", { name: "Sign in to deploy" }).click();
        await page.waitForURL(/\/login\?next=/);
        assert.equal(new URL(page.url()).searchParams.get("next"), target);
        await expect(page.getByLabel("Email address", { exact: true })).toBeVisible();

        await open(page, "/apps?app=comfyui-image");
        await expect(page.getByRole("heading", { name: "Image Generation models" })).toBeVisible();
        await expect(page.getByRole("link", { name: /FLUX.2 Klein 4B FP8/ })).toBeVisible();
        await expect(page.getByRole("link", { name: "Review deployment" })).toHaveCount(0);
        if (process.env.CORESOME_APPS_EXPECT_QWEN === "1") {
          await page.getByRole("link", { name: "Choose model: Qwen-Image-2512 FP8" }).click();
          await expect(page).toHaveURL(origin + "/apps/image/comfyui-image-qwen-image-2512-fp8");
          await expect(page.getByRole("heading", { name: "4 × RTX 5080" })).toBeVisible();
        }
        if (process.env.CORESOME_APPS_EXPECT_I2V === "1") {
          await open(page, "/apps/video");
          await page.getByRole("link", { name: "Choose model: Wan 2.2 I2V-A14B FP8" }).click();
          await expect(page.getByRole("heading", { name: "5 × RTX 5080" })).toBeVisible();
        }
        if (process.env.CORESOME_APPS_EXPECT_DOCS === "1") {
          await open(page, "/docs/model-catalog");
          const modelLink = page.getByRole("link", { name: "View setups for Wan 2.2 T2V-A14B FP8" });
          await expect(modelLink).toHaveAttribute("href", "/apps/video/comfyui-video-wan22-t2v-a14b-fp8");
          await modelLink.click();
          await expect(page.getByRole("heading", { name: "Choose a setup" })).toBeVisible();
        }
        if (viewport.isMobile) await page.getByRole("button", { name: "Open navigation" }).click();
        await page.getByRole("link", { name: /^(gpu cloud|gpus)$/i }).filter({ visible: true }).first().click();
        await expect(page).toHaveURL(origin + "/gpus");
        await expect(page.getByRole("heading", { name: "GPU Cloud", exact: true })).toBeVisible();
        if (viewport.isMobile) await page.getByRole("button", { name: /Show filters/ }).click();
        await expect(page.getByLabel("GPUs per host")).toBeVisible();
        assert.deepEqual(errors, []);
        results.push({ browser: label, version: browser.version(), theme, quote_price: reviewPrice,
          accessibility_violations: accessibility, passed: true });
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
}
writeFileSync(resolve(evidence, "live-model-first.json"), JSON.stringify({
  origin, checked_at: new Date().toISOString(), results, physical_devices: false,
  production_actions: "Public navigation and signed quote review through the real sign-in boundary",
}, null, 2) + "\n");
