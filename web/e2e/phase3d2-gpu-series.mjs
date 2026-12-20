import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const baseUrl = (
  process.env.CORESOME_GPU_SERIES_URL ?? "https://31.97.46.227:8443"
).replace(/\/$/, "");
const mode = process.env.CORESOME_GPU_SERIES_MODE ?? "after";
const deployLive = process.env.CORESOME_GPU_SERIES_DEPLOY === "1";
const accountPath =
  process.env.CORESOME_GPU_SERIES_ACCOUNT ??
  "/tmp/phase3c-browser-account-a.json";
const screenshotDir =
  process.env.CORESOME_GPU_SERIES_SCREENSHOT_DIR ??
  path.join(repoRoot, `screenshots/phase3d2/${mode}`);
const outputPath =
  process.env.CORESOME_GPU_SERIES_OUTPUT ??
  path.join(repoRoot, `docs/evidence/phase3d2-gpu-series-${mode}.json`);
const account = JSON.parse(fs.readFileSync(accountPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const result = {
  phase: "3D.2-gpu-series",
  mode,
  started_at: Math.floor(Date.now() / 1000),
  completed_at: null,
  passed: false,
  credentials_recorded: false,
  browser_events: [],
  screenshots: [],
};

function attach(page) {
  page.on("console", (message) => {
    if (message.type() === "error") {
      result.browser_events.push({ kind: "console", text: message.text().slice(0, 400) });
    }
  });
  page.on("pageerror", (error) => {
    result.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 400) });
  });
  page.on("requestfailed", (request) => {
    result.browser_events.push({
      kind: "requestfailed",
      url: request.url().slice(0, 400),
      reason: request.failure()?.errorText ?? "failed",
    });
  });
  page.on("response", (response) => {
    if (response.status() >= 400) {
      result.browser_events.push({
        kind: "http",
        status: response.status(),
        url: response.url().slice(0, 400),
      });
    }
  });
}

async function capture(page, name, fullPage = false) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(150);
  const filename = path.join(screenshotDir, `${name}.png`);
  await page.screenshot({
    path: filename,
    fullPage,
    animations: "disabled",
    timeout: 20_000,
  });
  result.screenshots.push(path.basename(filename));
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(100);
  }
}

async function login(page) {
  await page.goto(`${baseUrl}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function sessionFetch(page, pathname, options = {}) {
  return page.evaluate(
    async ({ pathname, options }) => {
      const csrf =
        document.cookie
          .split(";")
          .map((part) => part.trim())
          .find((part) => part.startsWith("coresome_csrf="))
          ?.split("=")
          .slice(1)
          .join("=") ?? "";
      const response = await fetch(pathname, {
        ...options,
        credentials: "same-origin",
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(options.headers ?? {}),
          ...(options.method && options.method !== "GET"
            ? { "X-CSRF-Token": decodeURIComponent(csrf) }
            : {}),
        },
        body: options.body ? JSON.stringify(options.body) : undefined,
      });
      const payload = await response.json().catch(() => ({}));
      return { status: response.status, payload };
    },
    { pathname, options },
  );
}

async function waitForDeployment(page, deploymentId, wanted, timeoutMs = 180_000) {
  const deadline = Date.now() + timeoutMs;
  let latest = null;
  while (Date.now() < deadline) {
    const response = await sessionFetch(
      page,
      `/api/v1/instances/${encodeURIComponent(deploymentId)}`,
    );
    assert.equal(response.status, 200, `instance status failed: ${JSON.stringify(response.payload)}`);
    latest = response.payload;
    if (wanted.includes(latest.status)) return latest;
    await page.waitForTimeout(2500);
  }
  throw new Error(`deployment did not reach ${wanted.join("/")} (last=${latest?.status})`);
}

async function waitForFleet(page, timeoutMs = 120_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    const response = await sessionFetch(page, "/api/v1/public/status");
    assert.equal(response.status, 200);
    last = response.payload;
    const fleet = last.fleet;
    if (
      fleet.hosts_online === 4 &&
      fleet.currently_available_gpus === 20 &&
      fleet.reserved_or_rented_gpus === 0
    ) {
      return last;
    }
    await page.waitForTimeout(2500);
  }
  throw new Error(`fleet did not return to 20 available / 0 rented: ${JSON.stringify(last?.fleet)}`);
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

let deploymentId = "";
try {
  const publicResponse = await fetch(`${baseUrl}/api/v1/public/offers`);
  assert.equal(publicResponse.status, 200);
  const catalog = await publicResponse.json();
  result.fleet = catalog.fleet;
  result.offers = catalog.offers.map((offer) => ({
    id: offer.id,
    model: offer.model,
    location: offer.location,
    available_count: offer.available_count,
    supported_gpu_counts: offer.supported_gpu_counts,
    pricing_mode: offer.pricing_mode,
    gpu_models: offer.gpu_models,
    gpu_hour_usd: offer.price.gpu_hour_usd,
  }));
  assert.equal(catalog.fleet.qualified_gpu_count, 20);
  assert.equal(catalog.fleet.available_gpu_count, 20);
  assert.equal(catalog.fleet.hosts_with_offers, 4);
  const series = catalog.offers.find((offer) => offer.pricing_mode === "mixed_rates");
  assert.ok(series);

  if (mode === "before") {
    assert.equal(catalog.offers.length, 6);
    assert.equal(series.model, "Mixed NVIDIA GPUs");
    assert.ok(catalog.offers.some((offer) => offer.model === "NVIDIA GeForce RTX 4080"));
    assert.ok(catalog.offers.some((offer) => offer.model === "NVIDIA GeForce RTX 4080 SUPER"));
  } else {
    assert.equal(catalog.offers.length, 4);
    assert.equal(series.model, "RTX 4080 Series");
    assert.equal(series.available_count, 4);
    assert.deepEqual(series.supported_gpu_counts, [1, 2, 3, 4]);
    assert.deepEqual(series.gpu_models, [
      "NVIDIA GeForce RTX 4080",
      "NVIDIA GeForce RTX 4080 SUPER",
    ]);
    assert.equal(catalog.filters.models.includes("Mixed NVIDIA GPUs"), false);
    assert.equal(catalog.filters.models.includes("NVIDIA GeForce RTX 4080"), false);
    assert.equal(catalog.filters.models.includes("NVIDIA GeForce RTX 4080 SUPER"), false);
  }

  const publicContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const publicPage = await publicContext.newPage();
  attach(publicPage);
  await publicPage.goto(`${baseUrl}/gpus`, { waitUntil: "domcontentloaded" });
  await publicPage.locator(".offer-line:not(.columns)").first().waitFor({ timeout: 30_000 });
  const offerCount = await publicPage.locator(".offer-line:not(.columns)").count();
  assert.equal(offerCount, mode === "before" ? 6 : 4);
  const marketplaceText = await publicPage.locator("main").innerText();
  assert.match(marketplaceText, /20\s+available/);
  assert.match(marketplaceText, /20\s+commercially qualified/);
  if (mode === "after") {
    assert.match(marketplaceText, /RTX 4080 Series/);
    assert.match(marketplaceText, /4 available/);
    assert.doesNotMatch(marketplaceText, /Mixed NVIDIA GPUs/);
  }
  await setTheme(publicPage, "light");
  await capture(publicPage, "gpu-cloud-light-1440", true);
  await setTheme(publicPage, "dark");
  await capture(publicPage, "gpu-cloud-dark-1440", true);
  await publicPage.setViewportSize({ width: 390, height: 844 });
  await setTheme(publicPage, "light");
  await capture(publicPage, "gpu-cloud-light-390", true);
  await publicContext.close();

  const customerContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await customerContext.newPage();
  attach(page);
  await login(page);
  await page.goto(
    `${baseUrl}/deploy?offer=${encodeURIComponent(series.id)}&count=4&template=ubuntu-cuda`,
    { waitUntil: "domcontentloaded" },
  );
  await page.getByRole("heading", { name: "Choose a live GPU offer" }).waitFor();
  assert.equal(
    await page.getByRole("button", { name: "4", exact: true }).getAttribute("aria-pressed"),
    "true",
  );
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.getByRole("heading", { name: "Choose your environment" }).waitFor();
  await page.getByRole("button", { name: /Ubuntu \+ CUDA/ }).waitFor();
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await page.waitForTimeout(1200);
  const deployText = await page.locator("main").innerText();
  assert.match(deployText, /0\.78/);
  assert.match(deployText, /28 vCPU/);
  assert.match(deployText, /64 GiB/);
  assert.match(deployText, /1 × RTX 4080(?! SUPER)/);
  assert.match(deployText, /3 × RTX 4080 SUPER/);
  if (mode === "after") {
    assert.match(deployText, /Allocated GPU models/);
    assert.doesNotMatch(deployText, /Mixed GPU set/);
  }
  await setTheme(page, "light");
  await capture(page, "configuration-review-light-1440", true);
  await setTheme(page, "dark");
  await capture(page, "configuration-review-dark-1440", true);

  if (mode === "after" && deployLive) {
    const quoteResponse = await fetch(
      `${baseUrl}/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(series.id)}&template_id=ubuntu-cuda&gpu_count=1&storage_gb=20`,
    );
    assert.equal(quoteResponse.status, 200);
    const quote = await quoteResponse.json();
    assert.equal(quote.totals.per_hour_usd, 0.18);
    assert.equal(quote.gpu_breakdown[0].model, "NVIDIA GeForce RTX 4080");
    const created = await sessionFetch(page, "/api/v1/instances", {
      method: "POST",
      headers: { "Idempotency-Key": `phase3d2-series-${crypto.randomUUID()}` },
      body: {
        name: `phase3d2-series-${Date.now()}`,
        offer_id: series.id,
        template_id: "ubuntu-cuda",
        gpu_count: 1,
        storage_gb: 20,
        ssh_key_id: "",
        expected_pricing_version: quote.pricing_version,
        expected_policy_version: quote.policy_version,
        expected_hourly_usd: quote.totals.per_hour_usd,
        confirm_price_change: false,
        env: {},
      },
    });
    assert.equal(created.status, 202, JSON.stringify(created.payload));
    deploymentId = created.payload.id;
    const ready = await waitForDeployment(page, deploymentId, ["READY"]);
    assert.equal(ready.gpu.models.length, 1);
    assert.equal(ready.gpu.models[0].model, "NVIDIA GeForce RTX 4080");
    assert.equal(ready.gpu.models[0].count, 1);
    assert.equal(ready.pricing.totals.per_hour_usd, 0.18);
    await page.goto(`${baseUrl}/dashboard/instances/${encodeURIComponent(deploymentId)}`, {
      waitUntil: "domcontentloaded",
    });
    await page.locator(".configuration-card").waitFor({ timeout: 30_000 });
    const instanceText = await page.locator("main").innerText();
    assert.match(instanceText, /Allocated GPUs/);
    assert.match(instanceText, /1 × RTX 4080/);
    assert.match(instanceText, /\$0\.1800 \/ hour simulated/);
    await setTheme(page, "light");
    await capture(page, "instance-details-light-1440", true);
    await setTheme(page, "dark");
    await capture(page, "instance-details-dark-1440", true);

    const terminated = await sessionFetch(
      page,
      `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`,
      { method: "POST", body: { acknowledge_data_loss: true } },
    );
    assert.equal(terminated.status, 202, JSON.stringify(terminated.payload));
    await waitForDeployment(page, deploymentId, ["TERMINATED"]);
    result.cleanup = { deployment_terminated: true, deployment_id: deploymentId };
    deploymentId = "";

    const publicPageAfter = await customerContext.newPage();
    attach(publicPageAfter);
    await publicPageAfter.goto(`${baseUrl}/gpus`, { waitUntil: "domcontentloaded" });
    const fleet = await waitForFleet(publicPageAfter);
    result.final_fleet = fleet.fleet;
    await publicPageAfter.close();
  }
  await customerContext.close();

  assert.equal(result.browser_events.length, 0, JSON.stringify(result.browser_events.slice(0, 4)));
  result.completed_at = Math.floor(Date.now() / 1000);
  result.passed = true;
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + "\n", { mode: 0o600 });
  console.log(JSON.stringify({ output: outputPath, passed: true, screenshots: result.screenshots.length }));
} finally {
  if (deploymentId) {
    try {
      const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
      const page = await context.newPage();
      await login(page);
      await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
        method: "POST",
        body: { acknowledge_data_loss: true },
      });
      await waitForDeployment(page, deploymentId, ["TERMINATED"]);
      await context.close();
    } catch (error) {
      console.error(`CLEANUP_REQUIRED deployment=${deploymentId} error=${String(error)}`);
    }
  }
  await browser.close();
}
