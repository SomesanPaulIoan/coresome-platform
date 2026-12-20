import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { chromium } from "@playwright/test";

const BASE_URL = (
  process.env.CORESOME_PHASE3C_PUBLIC_URL ?? "https://coresome.eu"
).replace(/\/$/, "");
const accountPath = process.env.CORESOME_PHASE3C_ACCOUNT_A;
const screenshotDir =
  process.env.CORESOME_PHASE3C_SCREENSHOT_DIR ??
  path.resolve("../screenshots/phase3c");
const workDir =
  process.env.CORESOME_PHASE3C_WORKDIR ?? "/tmp/coresome-phase3c-browser";
const outputPath = process.env.CORESOME_PHASE3C_OUTPUT;
const cspErrors = [];
if (!accountPath) throw new Error("Set CORESOME_PHASE3C_ACCOUNT_A");
const accountA = JSON.parse(fs.readFileSync(accountPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });

function trackCsp(page) {
  page.on("console", (message) => {
    if (
      message.type() === "error" &&
      /Content Security Policy|script-src/i.test(message.text())
    ) {
      cspErrors.push(message.text());
    }
  });
}

async function waitForImage(app, previousSrc, width, timeoutMs) {
  const image = app.locator(".result-media img").first();
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await image.count()) {
      const state = await image.evaluate((node) => ({
        src: node.src,
        complete: node.complete,
        width: node.naturalWidth,
        height: node.naturalHeight,
      }));
      if (
        state.complete &&
        state.width === width &&
        state.height === width &&
        (!previousSrc || state.src !== previousSrc)
      ) {
        return state.src;
      }
    }
    await app.waitForTimeout(250);
  }
  throw new Error("timed out waiting for a generated image");
}

async function waitForFileCards(app, count, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await app.locator(".file-card").count()) >= count) return;
    await app.waitForTimeout(250);
  }
  throw new Error(`timed out waiting for ${count} output files`);
}

async function waitForDecodedImages(app, count, timeoutMs) {
  const images = app.locator(".file-card img");
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if ((await images.count()) >= count) {
      const widths = await images.evaluateAll((nodes) =>
        nodes.map((node) => ({ complete: node.complete, width: node.naturalWidth })),
      );
      if (
        widths.slice(0, count).every((item) => item.complete && item.width > 0)
      ) {
        return;
      }
    }
    await app.waitForTimeout(250);
  }
  throw new Error(`timed out waiting for ${count} decoded asset thumbnails`);
}

async function waitForFullscreen(page, wanted) {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    if (Boolean(await page.evaluate(() => document.fullscreenElement)) === wanted) return;
    await page.waitForTimeout(100);
  }
  throw new Error("fullscreen state did not change");
}

async function clickDownload(page, trigger, target) {
  let lastError = null;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const [download] = await Promise.all([
        page.waitForEvent("download", { timeout: 60_000 }),
        trigger.click(),
      ]);
      await download.saveAs(target);
      if (!fs.existsSync(target) || fs.statSync(target).size === 0) {
        throw new Error("browser saved an empty download");
      }
      return;
    } catch (error) {
      lastError = error;
      await page.waitForTimeout(500);
    }
  }
  throw lastError;
}

function sha256File(filename) {
  return crypto.createHash("sha256").update(fs.readFileSync(filename)).digest("hex");
}

function pngSize(filename) {
  const buffer = fs.readFileSync(filename);
  assert.equal(buffer.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
  return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) };
}

function sanitizeResult(result) {
  return {
    ...result,
    credentials_recorded: false,
    one_time_connect_urls_recorded: false,
  };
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
          ...(options.body && typeof options.body !== "string"
            ? { "Content-Type": "application/json" }
            : {}),
          ...(options.headers ?? {}),
          ...(options.method && options.method !== "GET"
            ? { "X-CSRF-Token": decodeURIComponent(csrf) }
            : {}),
        },
        body:
          options.body && typeof options.body !== "string"
            ? JSON.stringify(options.body)
            : options.body,
      });
      const payload = await response.json().catch(() => ({}));
      return { status: response.status, payload };
    },
    { pathname, options },
  );
}

async function login(page) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(accountA.email);
  await page.locator('input[type="password"]').fill(accountA.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function setAccountThemeNoReload(page, wanted) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const preference = await page.evaluate(
      () => localStorage.getItem("coresome-theme-preference") ?? "dark",
    );
    if (preference === wanted) break;
    const response = page.waitForResponse(
      (item) =>
        item.url().endsWith("/api/v1/account/preferences") &&
        item.request().method() === "PUT",
    );
    await page.locator("button.theme-toggle").first().click();
    await response;
  }
  assert.equal(
    await page.evaluate(() => localStorage.getItem("coresome-theme-preference")),
    wanted,
  );
  await page.locator(`html[data-theme="${wanted}"]`).waitFor({ state: "attached" });
}

async function ensureAccountTheme(page, wanted, readySelector = ".overview-runway") {
  await setAccountThemeNoReload(page, wanted);
  // Clearing local storage and reloading proves the account preference is
  // restored from the backend, not merely remembered in this browser tab.
  await page.evaluate(() => localStorage.clear());
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.locator(readySelector).first().waitFor({ timeout: 30_000 });
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

async function publicTheme(page, wanted) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(100);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

async function capture(page, name, { fullPage = false } = {}) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(120);
  await page.screenshot({
    path: path.join(screenshotDir, `${name}.png`),
    fullPage,
    animations: "disabled",
    timeout: 20_000,
  });
}

async function waitStatus(page, deploymentId, accepted, timeoutMs = 360_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    let current;
    try {
      current = await sessionFetch(
        page,
        `/api/v1/instances/${encodeURIComponent(deploymentId)}`,
      );
    } catch {
      await page.waitForTimeout(1000);
      continue;
    }
    if (current.status === 200) {
      last = current.payload;
      if (accepted.includes(last.status)) return last;
      if (last.status === "FAILED") {
        throw new Error(`deployment failed: ${last.status_reason || "unknown"}`);
      }
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(`status timeout: ${last?.status ?? "unknown"}`);
}

async function openInstancePage(page, deploymentId) {
  let last = "";
  for (let attempt = 0; attempt < 3; attempt += 1) {
    await page.goto(
      `${BASE_URL}/dashboard/instances/${encodeURIComponent(deploymentId)}`,
      { waitUntil: "domcontentloaded" },
    );
    try {
      await page.locator(".workspace-card").waitFor({ timeout: 45_000 });
      return;
    } catch {
      last = await page.locator("main").innerText().catch(() => "");
      await page.waitForTimeout(1000);
    }
  }
  throw new Error(`instance page did not render: ${last.slice(0, 300)}`);
}

async function offers() {
  const response = await fetch(`${BASE_URL}/api/v1/public/offers`);
  assert.equal(response.status, 200);
  return (await response.json()).offers;
}

async function quote(offerId, templateId, gpuCount, storageGb, modelId = "") {
  const query = new URLSearchParams({
    offer_id: offerId,
    template_id: templateId,
    gpu_count: String(gpuCount),
    storage_gb: String(storageGb),
  });
  if (modelId) query.set("model_id", modelId);
  const response = await fetch(`${BASE_URL}/api/v1/public/pricing/quote?${query}`);
  const payload = await response.json();
  assert.equal(response.status, 200, `quote failed: ${JSON.stringify(payload)}`);
  return payload;
}

async function deploy(page, {
  name,
  offerId,
  templateId,
  gpuCount = 1,
  storageGb = 20,
  modelId = "",
  vcpus,
  memoryMb,
}) {
  const priced = await quote(offerId, templateId, gpuCount, storageGb, modelId);
  const body = {
    name,
    offer_id: offerId,
    template_id: templateId,
    gpu_count: gpuCount,
    storage_gb: storageGb,
    ssh_key_id: "",
    expected_pricing_version: priced.pricing_version,
    expected_policy_version: priced.policy_version,
    expected_hourly_usd: priced.totals.per_hour_usd,
    confirm_price_change: false,
    env: {},
  };
  if (modelId) body.model_id = modelId;
  if (vcpus !== undefined) {
    body.vcpus = vcpus;
    body.expected_vcpus = vcpus;
  }
  if (memoryMb !== undefined) {
    body.memory_mb = memoryMb;
    body.expected_memory_mb = memoryMb;
  }
  const created = await sessionFetch(page, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase3c-browser-${crypto.randomUUID()}` },
    body,
  });
  assert.equal(created.status, 202, `deployment failed: ${JSON.stringify(created.payload)}`);
  return { id: created.payload.id, quote: priced };
}

async function terminate(page, deploymentId) {
  if (!deploymentId) return "";
  await sessionFetch(
    page,
    `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`,
    { method: "POST", body: { acknowledge_data_loss: true } },
  );
  const ended = await waitStatus(page, deploymentId, ["TERMINATED"]);
  return ended.status;
}

async function openApplicationPopup(page, buttonName) {
  const popupPromise = page.waitForEvent("popup", { timeout: 30_000 });
  await page.getByRole("button", { name: buttonName }).click();
  const popup = await popupPromise;
  await popup.waitForURL(/\/workspace\/[0-9a-f]{32}\/?$/, { timeout: 30_000 });
  assert.equal(new URL(popup.url()).hash, "");
  await popup.locator("#status.ok").waitFor({ timeout: 60_000 });
  await popup.getByText("Application ready", { exact: true }).waitFor();
  return popup;
}

function zipEntries(filename) {
  return execFileSync(
    "python3",
    [
      "-c",
      "import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None; print('\\n'.join(z.namelist()))",
      filename,
    ],
    { encoding: "utf8" },
  )
    .trim()
    .split("\n")
    .filter(Boolean);
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});
const result = {
  phase: "3C-browser-acceptance",
  started_at: Math.floor(Date.now() / 1000),
  screenshots: [],
};
let genericId = "";
let creativeId = "";
let context;

try {
  const publicContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const publicPage = await publicContext.newPage();
  trackCsp(publicPage);
  await publicPage.goto(`${BASE_URL}/`, { waitUntil: "domcontentloaded" });
  await publicPage.locator(".home-app-card").first().waitFor({ timeout: 30_000 });
  await publicTheme(publicPage, "light");
  await capture(publicPage, "homepage-light-1440", { fullPage: true });
  await publicTheme(publicPage, "dark");
  await capture(publicPage, "homepage-dark-1440", { fullPage: true });
  await publicPage.setViewportSize({ width: 390, height: 844 });
  await publicTheme(publicPage, "light");
  await capture(publicPage, "homepage-light-390", { fullPage: true });
  await publicTheme(publicPage, "dark");
  await capture(publicPage, "homepage-dark-390", { fullPage: true });
  await publicContext.close();

  const liveOffers = await offers();
  result.fleet_offers = liveOffers.map((offer) => ({
    model: offer.model,
    location: offer.location,
    max_gpu_count: offer.max_gpu_count,
    supported_gpu_counts: offer.supported_gpu_counts,
    available_count: offer.available_count,
    gpu_hour_usd: offer.price.gpu_hour_usd,
    pricing_mode: offer.pricing_mode,
  }));
  const expectedCounts = [
    ["NVIDIA GeForce RTX 4090", "Bistrița, Romania", 5],
    ["NVIDIA GeForce RTX 5080", "Bistrița, Romania", 6],
    ["NVIDIA GeForce RTX 5080", "Năsăud, Romania", 5],
    ["RTX 4080 Series", "Bistrița, Romania", 4],
  ];
  assert.equal(liveOffers.length, 4);
  assert.equal(liveOffers.some((offer) => offer.model === "Mixed NVIDIA GPUs"), false);
  assert.equal(
    liveOffers.some((offer) => offer.model === "NVIDIA GeForce RTX 4080"),
    false,
  );
  assert.equal(
    liveOffers.some((offer) => offer.model === "NVIDIA GeForce RTX 4080 SUPER"),
    false,
  );
  for (const [model, location, count] of expectedCounts) {
    const offer = liveOffers.find((item) => item.model === model && item.location === location);
    assert.ok(offer, `missing offer ${model} ${location}`);
    assert.equal(offer.max_gpu_count, count);
    assert.deepEqual(offer.supported_gpu_counts, Array.from({ length: count }, (_, index) => index + 1));
  }

  context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    acceptDownloads: true,
  });
  // Headless Chrome exposes File System Access but cannot drive its native
  // Save As dialog. Disable that optional picker in this browser context so
  // the File Manager exercises its documented normal download fallback.
  await context.addInitScript(() => {
    try {
      Object.defineProperty(window, "showSaveFilePicker", {
        value: undefined,
        configurable: true,
      });
    } catch {
      // Older browsers do not expose the picker at all.
    }
  });
  const page = await context.newPage();
  trackCsp(page);
  context.on("page", trackCsp);
  await login(page);
  await ensureAccountTheme(page, "dark");

  await page.goto(`${BASE_URL}/gpus`, { waitUntil: "domcontentloaded" });
  await page.locator(".offer-line:not(.columns)").first().waitFor({ timeout: 30_000 });
  assert.match(await page.locator("body").innerText(), /Up to 6 on host/);
  await capture(page, "gpu-cloud-dark-1440", { fullPage: true });
  await setAccountThemeNoReload(page, "light");
  await capture(page, "gpu-cloud-light-1440", { fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "gpu-cloud-light-390", { fullPage: true });

  const series = liveOffers.find((item) => item.model === "RTX 4080 Series");
  assert.ok(series);
  assert.equal(series.available_count, 4);
  assert.deepEqual(series.supported_gpu_counts, [1, 2, 3, 4]);
  const seriesQuote = await quote(series.id, "ubuntu-cuda", 4, 80);
  assert.equal(seriesQuote.totals.per_hour_usd, 0.78);
  assert.equal(seriesQuote.configuration.vcpus, 28);
  assert.equal(seriesQuote.configuration.memory_mb, 64 * 1024);
  assert.equal(seriesQuote.gpu_breakdown.length, 4);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(
    `${BASE_URL}/deploy?offer=${encodeURIComponent(series.id)}&count=4&template=ubuntu-cuda`,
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
  await page.getByRole("heading", { name: /Calculate capacity|Capacity|Choose resources|Resources/i }).first().waitFor({ timeout: 30_000 }).catch(async () => {
    await page.locator(".quantity-picker, .resource-controls, .resource-grid").first().waitFor({ timeout: 30_000 });
  });
  await page.waitForFunction(
    () => {
      const text = document.querySelector("main")?.innerText ?? "";
      return /28 vCPU/i.test(text) && /64 GiB/i.test(text) && /0\.78/.test(text) && !/Updating price/i.test(text);
    },
    null,
    { timeout: 30_000 },
  );
  await page.waitForTimeout(500);
  const deployText = await page.locator("main").innerText();
  result.adaptive_gpu_first = {
    series_four_hourly_usd: seriesQuote.totals.per_hour_usd,
    series_four_vcpus: seriesQuote.configuration.vcpus,
    series_four_memory_mb: seriesQuote.configuration.memory_mb,
    page_shows_28_vcpu: /28 vCPU/i.test(deployText),
    page_shows_64_gib: /64 GiB/i.test(deployText),
    page_shows_078: /0\.78/.test(deployText),
    page_shows_exact_models:
      /1 × RTX 4080(?! SUPER)/.test(deployText) &&
      /3 × RTX 4080 SUPER/.test(deployText),
  };
  assert.equal(result.adaptive_gpu_first.page_shows_28_vcpu, true);
  assert.equal(result.adaptive_gpu_first.page_shows_64_gib, true);
  assert.equal(result.adaptive_gpu_first.page_shows_078, true);
  assert.equal(result.adaptive_gpu_first.page_shows_exact_models, true);
  await setAccountThemeNoReload(page, "light");
  await capture(page, "gpu-first-adaptive-light-1440", { fullPage: true });

  const rtx4090 = liveOffers.find(
    (item) => item.model === "NVIDIA GeForce RTX 4090" && item.deployable,
  );
  assert.ok(rtx4090);
  const generic = await deploy(page, {
    name: `phase3c-browser-workspace-${Date.now()}`,
    offerId: rtx4090.id,
    templateId: "ubuntu-cuda",
    gpuCount: 1,
    storageGb: 20,
  });
  genericId = generic.id;
  await waitStatus(page, genericId, ["READY"]);
  await openInstancePage(page, genericId);
  await setAccountThemeNoReload(page, "dark");
  await capture(page, "instance-overview-dark-1440");

  const openTerminal = page.getByRole("button", { name: /Open Terminal/ }).first();
  await openTerminal.click();
  const terminalDock = page.locator('section[aria-label="Integrated web terminal"]');
  await terminalDock.waitFor({ timeout: 30_000 });
  const terminalFrame = terminalDock.frameLocator('iframe[title="Web Terminal"]');
  await terminalFrame.locator(".connection-state.connected").waitFor({ timeout: 60_000 });
  await page.waitForTimeout(1500);
  const terminalInput = terminalFrame.locator(".terminal-pane.active .xterm-helper-textarea");
  await terminalInput.focus();
  await terminalInput.pressSequentially("printf 'CORESOME_PHASE3C_TERMINAL_OK\\n'");
  await terminalInput.press("Enter");
  await terminalFrame.locator(".xterm-rows").filter({ hasText: "CORESOME_PHASE3C_TERMINAL_OK" }).waitFor({
    timeout: 30_000,
  });
  // Embedded mode hides the standalone header; Ctrl+Shift+T is the
  // documented keyboard path for adding an independent PTY tab.
  await terminalInput.press("Control+Shift+T");
  await terminalFrame.getByRole("tab").nth(1).waitFor({ timeout: 30_000 });
  assert.equal(await terminalFrame.getByRole("tab").count(), 2);
  await openTerminal.click({ force: true });
  assert.equal(await page.locator('iframe[title="Web Terminal"]').count(), 1);

  const beforeBox = await terminalDock.boundingBox();
  const horizontalHandle = terminalDock.locator('[aria-label="Resize terminal panel"]');
  const handleBox = await horizontalHandle.boundingBox();
  assert.ok(beforeBox && handleBox);
  await page.mouse.move(handleBox.x + handleBox.width / 2, handleBox.y + handleBox.height / 2);
  await page.mouse.down();
  await page.mouse.move(handleBox.x + handleBox.width / 2, handleBox.y - 90);
  await page.mouse.up();
  await page.waitForTimeout(500);
  const afterBox = await terminalDock.boundingBox();
  assert.ok(afterBox && afterBox.height > beforeBox.height + 40);
  await terminalDock.getByRole("button", { name: "Minimize", exact: true }).click();
  await terminalDock.getByRole("button", { name: "Restore", exact: true }).click();
  await terminalDock.getByRole("button", { name: "Expand", exact: true }).click();
  assert.match(await terminalDock.getAttribute("class"), /expanded/);
  await terminalDock.getByRole("button", { name: "Dock", exact: true }).click();
  await terminalDock.getByRole("button", { name: "Fullscreen terminal" }).click();
  await waitForFullscreen(page, true);
  await terminalDock.getByRole("button", { name: "Fullscreen terminal" }).click();
  await waitForFullscreen(page, false);

  await page.getByRole("button", { name: /^File Manager/ }).click();
  const filesDock = page.locator('aside[aria-label="Integrated file manager"]');
  await filesDock.waitFor({ timeout: 30_000 });
  const filesFrame = filesDock.frameLocator('iframe[title="File Manager"]');
  await filesFrame.locator(".storage-meter").waitFor({ timeout: 60_000 });
  await filesFrame.getByRole("button", { name: "Upload files", exact: true }).waitFor();
  await filesFrame.getByRole("button", { name: "New folder", exact: true }).waitFor();
  assert.equal(await terminalDock.count(), 1);
  assert.equal(await filesDock.count(), 1);

  const uploadPath = path.join(workDir, "phase3c-retained.txt");
  fs.writeFileSync(uploadPath, "Coresome Phase 3C retained workspace\n", { mode: 0o600 });
  const uploadDigest = sha256File(uploadPath);
  await filesFrame.locator('input[type="file"]').setInputFiles(uploadPath);
  await filesFrame.locator(".transfer-row", { hasText: "phase3c-retained.txt" }).waitFor();
  await filesFrame.getByText("Upload complete").waitFor({ timeout: 60_000 });
  await filesFrame.getByText("phase3c-retained.txt").first().waitFor({ timeout: 60_000 });
  await setAccountThemeNoReload(page, "dark");
  await capture(page, "unified-workspace-dark-1440");
  await setAccountThemeNoReload(page, "light");
  await capture(page, "unified-workspace-light-1440");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "unified-workspace-light-390");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await setAccountThemeNoReload(page, "dark");

  await page.getByRole("button", { name: "Stop", exact: true }).click();
  const stopModal = page.getByRole("dialog");
  await stopModal.getByRole("heading", { name: "Stop instance and keep files?" }).waitFor();
  const stopText = await stopModal.innerText();
  result.stop_modal = {
    shows_running_cost: /Running cost/.test(stopText) && /0\.35/.test(stopText),
    shows_retained_storage: /Storage retained/.test(stopText) && /20 GiB/.test(stopText),
    shows_stopped_cost: /Stopped cost/.test(stopText) && /0\.000833/.test(stopText),
    shows_30_day_cost: /Estimated stopped cost/.test(stopText) && /0\.60/.test(stopText),
    warns_processes_stop: /Running processes will stop/.test(stopText),
    allows_file_download_without_gpu: /without restarting the GPU/.test(stopText),
  };
  assert.ok(Object.values(result.stop_modal).every(Boolean), JSON.stringify(result.stop_modal));
  await capture(page, "stop-confirmation-dark-1440");
  await stopModal.getByRole("button", { name: "Stop and keep files", exact: true }).click();
  const stopped = await waitStatus(page, genericId, ["STOPPED"]);
  assert.equal(stopped.storage.gpu_released, true);
  await page.getByRole("heading", { name: "Stopped — Files retained" }).waitFor({ timeout: 30_000 });
  assert.match(await page.locator("main").innerText(), /GPU RELEASED/);
  await capture(page, "stopped-instance-dark-1440", { fullPage: true });
  await setAccountThemeNoReload(page, "light");
  await capture(page, "stopped-instance-light-1440", { fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "stopped-instance-light-390", { fullPage: true });
  await page.setViewportSize({ width: 1440, height: 1000 });

  await page.getByRole("button", { name: "Open File Manager", exact: true }).click();
  const stoppedFiles = page.locator('aside[aria-label="Integrated file manager"]');
  await stoppedFiles.waitFor({ timeout: 30_000 });
  const stoppedFrame = stoppedFiles.frameLocator('iframe[title="File Manager"]');
  await stoppedFrame.locator(".storage-meter").waitFor({ timeout: 120_000 });
  const downloadLink = stoppedFrame.getByRole("button", { name: "Download phase3c-retained.txt" });
  await downloadLink.waitFor({ timeout: 60_000 });
  const stoppedDownload = path.join(workDir, "phase3c-stopped-downloaded.txt");
  await clickDownload(page, downloadLink, stoppedDownload);
  assert.equal(sha256File(stoppedDownload), uploadDigest);
  await capture(page, "stopped-file-manager-light-1440");
  result.stopped_file_access = {
    gpu_released: true,
    integrated_file_manager_opened: true,
    download_sha256_matches_upload: true,
  };

  const workspaceResult = {
    terminal_connected: true,
    terminal_command_verified: true,
    terminal_multiple_tabs: true,
    repeated_open_kept_one_session_frame: true,
    terminal_resize_height_before: Math.round(beforeBox.height),
    terminal_resize_height_after: Math.round(afterBox.height),
    terminal_minimize_restore: true,
    terminal_expand_dock: true,
    terminal_fullscreen: true,
    terminal_and_files_coexisted: true,
    file_upload_verified: true,
  };
  result.unified_workspace = workspaceResult;

  const comfyOffer = liveOffers.find(
    (item) => item.model === "NVIDIA GeForce RTX 4090" && item.deployable,
  );
  assert.ok(comfyOffer);
  const creative = await deploy(page, {
    name: `phase3c-browser-sdxl-${Date.now()}`,
    offerId: comfyOffer.id,
    templateId: "comfyui-image",
    gpuCount: 1,
    storageGb: 20,
    modelId: "comfyui-image-sdxl-base-1.0",
  });
  creativeId = creative.id;
  await waitStatus(page, creativeId, ["READY"], 480_000);
  await openInstancePage(page, creativeId);
  await setAccountThemeNoReload(page, "dark");
  let app = await openApplicationPopup(page, /Open ComfyUI/);
  assert.equal(await app.locator("html").getAttribute("data-theme"), "dark");
  await app.getByText(/Pre-downloaded/).first().waitFor({ timeout: 30_000 });
  await app.locator("#comfy-model").selectOption("sdxl-base-1.0");
  await app.locator("#comfy-workflow").selectOption("text_to_image");
  await app.locator("#comfy-prompt").fill("A premium European GPU cloud control room with cool blue lighting");
  await app.locator("#comfy-negative").fill("blurry, watermark, text, low quality");
  const advanced = app.locator("details.advanced-settings");
  assert.equal(await advanced.getAttribute("open"), null);
  await advanced.locator("summary").click();
  await app.locator("#comfy-width").fill("1024");
  await app.locator("#comfy-height").fill("1024");
  await app.locator("#comfy-steps").fill("10");
  await app.getByRole("button", { name: "Generate", exact: true }).click();
  const firstImage = app.locator(".result-media img").first();
  await firstImage.waitFor({ timeout: 300_000 });
  await waitForImage(app, null, 1024, 300_000);
  // The Outputs view is the default asset panel. Require the generated
  // thumbnail to appear and decode before testing the separate main preview
  // download link.
  await app.locator(".file-card img").first().waitFor({ timeout: 60_000 });
  await waitForDecodedImages(app, 1, 60_000);
  await capture(app, "creative-studio-generate-dark-1440", { fullPage: true });
  const firstOutput = path.join(workDir, "phase3c-sdxl-first.png");
  await clickDownload(
    app,
    app.getByRole("link", { name: "Download result" }),
    firstOutput,
  );
  assert.deepEqual(pngSize(firstOutput), { width: 1024, height: 1024 });
  const firstSrc = await firstImage.getAttribute("src");

  await app.locator("#comfy-prompt").fill("A mountain observatory above a layer of clouds at sunrise");
  await app.locator("#comfy-steps").fill("8");
  await app.getByRole("button", { name: "Generate", exact: true }).click();
  await waitForImage(app, firstSrc, 1024, 300_000);

  await app.locator('button[data-view="outputs"]').click();
  await app.locator(".file-card").first().waitFor({ timeout: 60_000 });
  await waitForFileCards(app, 2, 120_000);
  await waitForDecodedImages(app, 2, 60_000);
  assert.ok(await app.locator(".file-card img").count() >= 2);
  await capture(app, "creative-studio-outputs-dark-1440", { fullPage: true });

  const cards = app.locator(".file-card");
  const outputNames = await cards.locator(".file-card-title strong").allInnerTexts();
  for (const name of outputNames.slice(0, 2)) {
    await cards.filter({ hasText: name }).first().locator('input[type="checkbox"]').check();
  }
  const zipPath = path.join(workDir, "phase3c-sdxl-outputs.zip");
  await clickDownload(
    app,
    app.getByRole("button", { name: "Download ZIP", exact: true }),
    zipPath,
  );
  const zipNames = zipEntries(zipPath).sort();
  assert.deepEqual(zipNames, outputNames.slice(0, 2).sort());

  await app.locator('button[data-view="inputs"]').click();
  await app.getByRole("heading", { name: "Inputs", exact: true }).waitFor();
  const inputBytes = fs.readFileSync(firstOutput).toString("base64");
  await app.evaluate((base64) => {
    const raw = atob(base64);
    const bytes = new Uint8Array(raw.length);
    for (let index = 0; index < raw.length; index += 1) bytes[index] = raw.charCodeAt(index);
    const transfer = new DataTransfer();
    transfer.items.add(new File([bytes], "phase3c-sdxl-input.png", { type: "image/png" }));
    const zone = document.getElementById("files-drop-zone");
    for (const type of ["dragenter", "dragover", "drop"]) {
      zone.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: transfer }));
    }
  }, inputBytes);
  const inputCard = app.locator(".file-card").filter({ hasText: "phase3c-sdxl-input.png" });
  await inputCard.waitFor({ timeout: 120_000 });
  await inputCard.getByRole("button", { name: "Use in workflow" }).click();
  assert.equal(await app.locator("#comfy-workflow").inputValue(), "image_to_image");
  const imageToImagePreviousSrc = await app.locator(".result-media img").first().getAttribute("src");
  await app.locator("#comfy-prompt").fill("Transform the control room into a polished watercolor illustration");
  await app.locator("#comfy-steps").fill("6");
  await app.getByRole("button", { name: "Generate", exact: true }).click();
  await waitForImage(app, imageToImagePreviousSrc, 1024, 300_000);
  await app.locator('button[data-view="outputs"]').click();
  await waitForFileCards(app, 3, 120_000);
  await waitForDecodedImages(app, 3, 60_000);
  await capture(app, "creative-studio-ipd-dark-1440", { fullPage: true });
  await app.close();

  await setAccountThemeNoReload(page, "light");
  app = await openApplicationPopup(page, /Open ComfyUI/);
  assert.equal(await app.locator("html").getAttribute("data-theme"), "light");
  await app.locator('button[data-view="outputs"]').click();
  await app.locator(".file-card").first().waitFor({ timeout: 60_000 });
  await waitForDecodedImages(app, 3, 60_000);
  await capture(app, "creative-studio-outputs-light-1440", { fullPage: true });
  await app.setViewportSize({ width: 390, height: 844 });
  await capture(app, "creative-studio-outputs-light-390", { fullPage: true });
  await app.locator("#theme-toggle").click();
  assert.equal(await app.locator("html").getAttribute("data-theme"), "dark");
  await capture(app, "creative-studio-outputs-dark-390", { fullPage: true });

  result.creative_studio = {
    inherited_dark_theme: true,
    inherited_light_theme_after_reload: true,
    shared_model_pre_downloaded: true,
    text_to_image_1024: true,
    direct_browser_download: {
      width: 1024,
      height: 1024,
      bytes: fs.statSync(firstOutput).size,
      sha256: sha256File(firstOutput),
    },
    drag_drop_input: true,
    reuse_output_as_input: true,
    image_to_image_1024: true,
    automatic_outputs: 3,
    thumbnails_decoded: true,
    multi_select_zip: { entries: zipNames, bytes: fs.statSync(zipPath).size },
    mobile_responsive: true,
  };

  result.cleanup = {
    generic: await terminate(page, genericId),
    creative: await terminate(page, creativeId),
  };
  assert.deepEqual(cspErrors, [], `CSP errors: ${cspErrors.join(" | ")}`);
  result.csp_errors = 0;
  genericId = "";
  creativeId = "";
  result.passed = true;
  result.finished_at = Math.floor(Date.now() / 1000);
  if (outputPath) {
    fs.mkdirSync(path.dirname(outputPath), { recursive: true });
    fs.writeFileSync(
      outputPath,
      `${JSON.stringify(sanitizeResult(result), null, 2)}\n`,
      { mode: 0o644 },
    );
  }
  console.log("PHASE3C_BROWSER_ACCEPTANCE_OK");
} finally {
  if (context) {
    if (genericId) await terminate(context.pages()[0], genericId).catch(() => undefined);
    if (creativeId) await terminate(context.pages()[0], creativeId).catch(() => undefined);
    await context.close().catch(() => undefined);
  }
  await browser.close();
}
