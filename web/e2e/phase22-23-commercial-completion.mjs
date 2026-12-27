import assert from "node:assert/strict";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium, expect } from "@playwright/test";

const origin = process.env.CORESOME_APPS_ORIGIN ?? "https://coresome.eu";
const output = resolve(process.env.CORESOME_APPS_TEST_OUTPUT ?? "/tmp/coresome-commercial-completion");
mkdirSync(output, { recursive: true });

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 980 } });
  if (process.env.CORESOME_AXE_PATH) await page.addInitScript({ path: process.env.CORESOME_AXE_PATH });
  const headings = page.locator(".apps-hardware");

  async function quote(offer, expectedRate, gpuCount) {
    const response = page.waitForResponse(item => item.url().includes("/public/pricing/quote?") &&
      new URL(item.url()).searchParams.get("gpu_count") === String(gpuCount));
    await offer.getByRole("link", { name: /Review deployment/ }).first().click();
    const result = await (await response).json();
    assert.ok(result.quote_signature);
    assert.equal(result.configuration.gpu_count, gpuCount);
    assert.equal(result.totals.per_hour_usd, expectedRate);
    assert.equal(result.stopped_totals.per_hour_usd, 0);
    assert.equal("selected_gpu_uuids" in result, false);
  }

  async function accessibility() {
    if (!process.env.CORESOME_AXE_PATH) return null;
    const findings = await page.evaluate(async () => {
      const { violations } = await window.axe.run({
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
      });
      return violations.map(item => item.id);
    });
    assert.deepEqual(findings, []);
    return true;
  }

  const video = "/apps/video/comfyui-video-wan22-t2v-a14b-fp8";
  await page.goto(origin + video);
  await expect(page.getByRole("heading", { name: "Choose a setup" })).toBeVisible();
  for (const [label, duration] of [["4 × RTX 4090", "226.71"], ["5 × RTX 5080", "289.47"], ["6 × RTX 5080", "290.55"]]) {
    const option = headings.filter({ has: page.getByRole("heading", { name: label, exact: true }) });
    await expect(option.getByText(duration + " s generation", { exact: false })).toBeVisible();
  }
  const videoAccessibility = await accessibility();
  await page.screenshot({ path: resolve(output, "wan-setup.jpg"), type: "jpeg" });
  for (const count of [5, 6]) {
    await page.goto(origin + video);
    const option = headings.filter({ has: page.getByRole("heading", { name: count + " × RTX 5080", exact: true }) });
    await quote(option, count === 5 ? 1.35 : 1.62, count);
  }

  const training = "/apps/training/finetune-qwen3-0.6b-pytorch";
  await page.goto(origin + training);
  const guided = headings.filter({ hasText: "Includes Training Studio and Web Terminal." });
  await expect(guided).toHaveCount(2);
  const trainingAccessibility = await accessibility();
  await page.screenshot({ path: resolve(output, "training-setup.jpg"), type: "jpeg" });
  for (const [gpu, rate] of [["RTX 4080 SUPER", 0.20], ["RTX 5080", 0.27]]) {
    await page.goto(origin + training);
    const offer = guided.filter({ has: page.getByRole("heading", { name: "1 × " + gpu, exact: true }) });
    await quote(offer, rate, 1);
  }

  writeFileSync(resolve(output, "browser.json"), JSON.stringify({
    production: true, physicalPhoneTested: false, browser: browser.version(),
    wanSignedQuotes: [5, 6], guidedTrainingSignedQuotes: ["RTX 4080 SUPER", "RTX 5080"],
    videoAccessibility, trainingAccessibility,
  }, null, 2) + "\n");
} finally {
  await browser.close();
}
