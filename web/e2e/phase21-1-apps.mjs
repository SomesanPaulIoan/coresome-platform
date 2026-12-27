import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, devices, expect, webkit } from "@playwright/test";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const root = resolve(repo, "web/dist");
const evidence = process.env.CORESOME_APPS_TEST_OUTPUT ?? resolve(repo, "docs/evidence/phase21-1");
mkdirSync(evidence, { recursive: true });
const app = {
  id: "comfyui-video", name: "Video generation", browser_mode: "guided",
  summary: "Make short clips", compatible: true, deployable: true,
};
const additionalApps = [
  { ...app, id: "comfyui-image" },
  { ...app, id: "jupyterlab", browser_mode: "jupyter", name: "JupyterLab", compatible_configurations: [] },
];
const base = {
  template_id: app.id, gpu_model: "NVIDIA GeForce RTX 4090", gpu_count: 1,
  vram_per_gpu_gb: 24, aggregate_vram_gb: 24, available: true, available_count: 1,
  included_vcpus: 8, included_memory_gib: 20, included_storage_gib: 149,
  hourly_usd: 0.35, precision: "FP16", expected_performance: {
    generation_seconds: 31.06, width: 832, height: 480, frames: 49, steps: 20,
  },
};
const configs = [
  { ...base, id: "one", configuration_id: "mc-one", offer_id: "offer-one",
    location: "Bistrița, Romania", recommended: true, lowest_cost: true,
    performance_comparison: { workload: ["generation", "FP16", "video", 832, 480, 20, 49], rate: 1 / 31.06 } },
  { ...base, id: "two", configuration_id: "mc-two", offer_id: "offer-two",
    location: "Năsăud, Romania", hourly_usd: 0.37, gpu_model: "NVIDIA GeForce RTX 5080", gpu_count: 2,
    vram_per_gpu_gb: 16, aggregate_vram_gb: 32,
    performance_comparison: { workload: ["generation", "FP16", "video", 832, 480, 20, 49], rate: 1 / 28 } },
];
const samePackageElsewhere = {
  ...configs[0], id: "busy", configuration_id: "mc-busy", offer_id: "offer-busy",
  location: "Cluj-Napoca, Romania", available: false, recommended: false, lowest_cost: false,
  availability_reason: "Temporarily out of capacity.",
};
const model = {
  id: "comfyui-video-wan22-ti2v-5b", name: "Wan 2.2 TI2V 5B", template_id: app.id,
  version: "2.2", license: "Apache-2.0", precision: "FP16", configurations: configs,
  compatibility_status: "available", deployable: true, compatible: true,
};
const unsupported = {
  ...model, id: "wan-research", name: "Wan research candidate", compatibility_status: "not_qualified",
  deployable: false, compatible: false, configurations: [],
};
const coming = { ...unsupported, id: "wan-coming-soon", name: "Wan pending profile", qualification_state: "pending" };
const premium = {
  ...model, id: "comfyui-video-wan22-t2v-a14b-fp8", name: "Wan 2.2 T2V-A14B FP8",
  limits: { creator_studio: true, creative_profile: "premium" },
  configurations: [{
    ...configs[0], id: "a14b", configuration_id: "mc-a14b", gpu_count: 4, aggregate_vram_gb: 96,
    included_vcpus: 32, included_memory_gib: 80, included_storage_gib: 568,
    hourly_usd: 1.4, parallelism: "component_placement", precision: "Scaled FP8",
    expected_performance: { generation_seconds: 203.294, width: 832, height: 480, frames: 49, steps: 20 },
  }],
};
const user = {
  id: "browser-fixture", email: "browser@example.test", display_name: "Browser fixture", role: "customer",
  status: "APPROVED", email_verified: true, can_deploy: true, theme_preference: "light",
};
const image = {
  ...model, id: "comfyui-image-flux2-klein-4b", template_id: "comfyui-image",
  name: "FLUX.2 Klein 4B FP8", configurations: [],
};
let lost = false;
let noCapacity = false;
let submissions = [];

function json(res, status, value) {
  res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  res.end(JSON.stringify(value));
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  const path = url.pathname;
  if (path === "/api/v1/auth/session") return json(res, 200, { authenticated: true, user, csrf_token: "fixture" });
  if (path === "/api/v1/billing/summary") return json(res, 200, { available_after_open_usage_usd: 10 });
  if (path === "/api/v1/public/apps") return json(res, 200, { apps: [app, ...additionalApps] });
  if (path === "/api/v1/public/models") return json(res, 200, { models: [
    { ...model, configurations: configs.map((item, index) => ({
      ...item, available: !noCapacity && !(lost && index === 0), recommended: !noCapacity && index === Number(lost),
    })).concat(samePackageElsewhere), compatibility_status: noCapacity ? "temporarily_unavailable" : "available" },
    unsupported, coming, image, premium,
  ] });
  if (path === `/api/v1/public/models/${model.id}/compatibility`) return json(res, 200, {
    combinations: [
      { ...configs[0], compatibility_status: "available" },
      { ...configs[1], compatibility_status: "not_qualified", gpu_count: 3, reason: "Requires a measured sharding profile." },
      { ...configs[1], compatibility_status: "incompatible", gpu_count: 1, reason: "Insufficient memory on one device." },
    ],
  });
  if (path === "/api/v1/public/pricing/quote") {
    const configuration = configs.find((item) => item.configuration_id === url.searchParams.get("model_configuration_id"));
    assert(configuration);
    assert.equal(url.searchParams.get("offer_id"), configuration.offer_id);
    assert.equal(url.searchParams.get("template_id"), app.id);
    assert.equal(url.searchParams.get("gpu_count"), String(configuration.gpu_count));
    return json(res, 200, {
      quote_id: "quote-" + configuration.id, quote_signature: "fixture-signed",
      signature_expires_at: Math.floor(Date.now() / 1000) + 60,
      offer_id: configuration.offer_id, template_id: app.id,
      model_configuration_id: configuration.configuration_id, pricing_version: 3, policy_version: 4,
      configuration: { gpu_count: configuration.gpu_count, vcpus: 8, memory_gib: 20, storage_gib: 149 },
      totals: { per_hour_usd: configuration.hourly_usd }, stopped_totals: { per_hour_usd: 0 },
    });
  }
  if (path === "/api/v1/instance-names") {
    return json(res, 200, { name: "video-1", reservation_token: "fixture-reservation" });
  }
  if (path === "/api/v1/instances" && req.method === "POST") {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const body = JSON.parse(Buffer.concat(chunks));
    submissions.push(body);
    if (!lost) {
      lost = true;
      return json(res, 409, { code: "CAPACITY_CHANGED", message: "Capacity changed. Pick another configuration." });
    }
    return json(res, 201, { id: "fixture-deployment" });
  }
  if (path.startsWith("/api/")) return json(res, 200, {});
  const asset = path.startsWith("/assets/") || path.startsWith("/brand/") || path.startsWith("/docs/benchmarks/");
  const type = path.endsWith(".js") ? "application/javascript" :
    path.endsWith(".css") ? "text/css" : path.endsWith(".svg") ? "image/svg+xml" : path.endsWith(".jpg") ? "image/jpeg" : "text/html";
  try {
    const file = readFileSync(resolve(root, asset ? "." + path : "index.html"));
    res.writeHead(200, { "Content-Type": type });
    res.end(file);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((done) => server.listen(0, "127.0.0.1", done));
const origin = `http://127.0.0.1:${server.address().port}`;
const results = [];

try {
  for (const [label, engine, viewport] of [
    ["desktop", chromium, { viewport: { width: 1440, height: 1040 } }],
    ["laptop-dark", chromium, { viewport: { width: 1140, height: 900 }, colorScheme: "dark" }],
    ["tablet-dark", chromium, { viewport: { width: 820, height: 1024 }, colorScheme: "dark" }],
    ["android-chromium", chromium, devices["Pixel 7"]],
    ["ios-webkit", webkit, devices["iPhone 13"]],
  ]) {
    lost = false;
    noCapacity = false;
    submissions = [];
    user.theme_preference = viewport.colorScheme ?? "light";
    const browser = await engine.launch();
    try {
      const context = await browser.newContext(viewport);
      if (process.env.CORESOME_AXE_PATH) await context.addInitScript({ path: process.env.CORESOME_AXE_PATH });
      const page = await context.newPage();
      await page.goto(origin + "/apps");
      await page.getByRole("link", { name: /Video Generation/ }).click();
      await expect(page).toHaveURL(origin + "/apps/video");
      await expect(page.getByRole("heading", { name: "Video Generation models" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Review deployment" })).toHaveCount(0);
      await expect(page.getByRole("main").getByRole("link", { name: "GPU Cloud" })).toHaveCount(0);
      await expect(page.getByRole("link", { name: "View details: Wan pending profile" })).toBeVisible();
      await expect(page.getByText("Coming soon", { exact: true })).toBeVisible();
      if (process.env.CORESOME_AXE_PATH) {
        const findings = await page.evaluate(async () => (await window.axe.run({
          runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
        })).violations.map(({ id, nodes }) => ({ id, targets: nodes.map((entry) => entry.target) })));
        assert.deepEqual(findings, []);
      }
      await page.getByRole("link", { name: "Choose model: Wan 2.2 T2V-A14B FP8" }).click();
      await expect(page).toHaveURL(origin + "/apps/video/comfyui-video-wan22-t2v-a14b-fp8");
      await expect(page.getByRole("heading", { name: "Choose a setup" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "4 × RTX 4090" })).toBeVisible();
      await expect(page.getByText("$1.4000/hr")).toBeVisible();
      await page.getByText("Hardware details", { exact: true }).click();
      await expect(page.getByText("96 GiB", { exact: true })).toBeVisible();
      await page.getByText("Hardware details", { exact: true }).click();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.screenshot({ path: resolve(evidence, `apps-premium-${label}.jpg`), type: "jpeg", fullPage: true, quality: 87 });
      await page.getByRole("link", { name: "Video Generation models" }).click();
      await page.getByRole("link", { name: /Wan research candidate/ }).click();
      await expect(page.getByRole("heading", { name: "Not currently supported." })).toBeVisible();
      await expect(page.getByRole("link", { name: "Review deployment" })).toHaveCount(0);
      await page.getByRole("link", { name: "Video Generation models" }).click();
      await page.getByRole("link", { name: /Wan 2.2 TI2V 5B/ }).first().click();
      await expect(page.getByText("Recommended", { exact: true })).toBeVisible();
      await expect(page.getByRole("heading", { name: "1 × RTX 4090", exact: true })).toHaveCount(1);
      await expect(page.getByText("Cluj-Napoca, Romania", { exact: true })).toBeVisible();
      await expect(page.getByRole("link", { name: /Review deployment.*Cluj/ })).toHaveCount(0);
      const sort = page.getByLabel("Sort by");
      await sort.selectOption("performance");
      await expect(page.locator(".apps-hardware h3").first()).toHaveText("2 × RTX 5080");
      await sort.selectOption("price");
      await expect(page.locator(".apps-hardware h3").first()).toHaveText("1 × RTX 4090");
      await sort.selectOption("availability");
      await page.getByText("Other GPU configurations", { exact: true }).click();
      await expect(page.getByText("Qualification required", { exact: true })).toBeVisible();
      await expect(page.getByText("Incompatible", { exact: true })).toBeVisible();
      if (process.env.CORESOME_AXE_PATH) {
        const findings = await page.evaluate(async () => (await window.axe.run({
          runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
        })).violations.map(({ id, nodes }) => ({ id, targets: nodes.map((entry) => entry.target) })));
        assert.deepEqual(findings, []);
      }
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.screenshot({ path: resolve(evidence, `apps-${label}.jpg`), type: "jpeg", fullPage: true, quality: 87 });
      noCapacity = true;
      await page.getByRole("button", { name: "Check availability" }).click();
      await expect(page.getByRole("heading", { name: "Temporarily out of capacity." })).toBeVisible();
      await expect(page.getByRole("link", { name: "Review deployment" })).toHaveCount(0);
      noCapacity = false;
      await page.getByRole("button", { name: "Check availability" }).click();
      await page.getByRole("link", { name: "Review deployment" }).first().click();
      await expect(page.getByRole("heading", { name: "Review application deployment" })).toBeVisible();
      await expect(page.getByText("video-1", { exact: true })).toBeVisible();
      await expect(page.getByText("$0.3500/hr")).toBeVisible();
      if (label === "desktop") {
        await page.screenshot({ path: resolve(evidence, "apps-review.jpg"), type: "jpeg", fullPage: true, quality: 87 });
      }
      await page.getByRole("button", { name: "Deploy application" }).click();
      await expect(page.getByRole("alert")).toContainText("Capacity changed");
      await expect(page.getByRole("heading", { name: "Temporarily out of capacity." })).toBeVisible();
      await page.getByRole("link", { name: "View options" }).click();
      await page.getByRole("link", { name: "Review deployment" }).click();
      await page.getByRole("button", { name: "Deploy application" }).click();
      await page.waitForURL("**/dashboard/instances/fixture-deployment");
      assert.deepEqual(submissions.map((body) => [
        body.offer_id, body.model_id, body.model_configuration_id, body.expected_quote_id,
        body.expected_quote_signature, body.expected_hourly_usd, body.storage_gb, body.name_source,
      ]), [
        ["offer-one", model.id, "mc-one", "quote-one", "fixture-signed", 0.35, 149, "automatic"],
        ["offer-two", model.id, "mc-two", "quote-two", "fixture-signed", 0.37, 149, "automatic"],
      ]);
      results.push({ label, browser_version: browser.version(), passed: true });
    } finally {
      await browser.close();
    }
  }
  writeFileSync(resolve(evidence, "apps-browser.json"), JSON.stringify({
    results, fixture: true, device_hardware: false,
    covered: ["model selection", "recommendation", "grouped location choices", "capacity states", "price and measured sorting",
      "hardware compatibility", "capacity refresh", "quote", "conflict and reselection"],
  }, null, 2) + "\n");
} finally {
  server.close();
}
