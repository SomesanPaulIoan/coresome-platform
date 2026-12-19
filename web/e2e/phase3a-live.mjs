import assert from "node:assert/strict";
import crypto from "node:crypto";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const PUBLIC_URL = process.env.CORESOME_PHASE3A_PUBLIC_URL ?? "https://31.97.46.227:8443";
const PRIVATE_URL = process.env.CORESOME_PHASE3A_PRIVATE_URL ?? "http://100.119.169.43:8443";
const accountAPath = process.env.CORESOME_PHASE3A_ACCOUNT_A;
const accountBPath = process.env.CORESOME_PHASE3A_ACCOUNT_B;
const zeroPath = process.env.CORESOME_PHASE3A_ZERO;
const adminPath = process.env.CORESOME_PHASE3A_ADMIN;
const workDir = process.env.CORESOME_PHASE3A_WORKDIR;
const screenshotDir = process.env.CORESOME_PHASE3A_SCREENSHOT_DIR ?? "screenshots/phase3a";
if (!accountAPath || !accountBPath || !zeroPath || !adminPath || !workDir) {
  throw new Error("Set CORESOME_PHASE3A_ACCOUNT_A, _B, _ZERO, _ADMIN and _WORKDIR");
}
const accountA = JSON.parse(fs.readFileSync(accountAPath, "utf8"));
const accountB = JSON.parse(fs.readFileSync(accountBPath, "utf8"));
const accountZero = JSON.parse(fs.readFileSync(zeroPath, "utf8"));
const accountAdmin = JSON.parse(fs.readFileSync(adminPath, "utf8"));
fs.mkdirSync(workDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

const summary = {
  public_url: PUBLIC_URL,
  started_at: new Date().toISOString(),
  scenarios: {},
};
const startAt = process.env.CORESOME_PHASE3A_START_AT ?? "A";
const cleanupDeployments = new Map();

function rememberDeployment(page, deploymentId) {
  cleanupDeployments.set(deploymentId, page);
}

function writeWorkFile(name, contents) {
  const output = path.join(workDir, name);
  fs.writeFileSync(output, contents, { mode: 0o600 });
  return output;
}

function sha256File(filename) {
  return crypto.createHash("sha256").update(fs.readFileSync(filename)).digest("hex");
}

async function sessionFetch(page, pathname, options = {}) {
  return page.evaluate(
    async ({ pathname, options }) => {
      const csrf = document.cookie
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

async function login(page, base, account) {
  await page.context().clearCookies();
  await page.goto(`${base}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function waitStatus(page, deploymentId, accepted, timeoutMs = 300_000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    let result;
    try {
      result = await sessionFetch(page, `/api/v1/instances/${encodeURIComponent(deploymentId)}`);
    } catch (error) {
      if (!String(error).includes("Failed to fetch")) throw error;
      await page.waitForTimeout(1000);
      continue;
    }
    if (result.status === 200) {
      last = result.payload;
      if (accepted.includes(last.status)) return last;
    }
    await page.waitForTimeout(1000);
  }
  throw new Error(`status timeout for ${deploymentId}: ${last?.status ?? "unknown"}`);
}

async function restartAndWait(page, deploymentId) {
  await page.goto(`${PUBLIC_URL}/dashboard/instances/${encodeURIComponent(deploymentId)}`, { waitUntil: "domcontentloaded" });
  const response = page.waitForResponse((item) => item.url().endsWith(`/${deploymentId}/restart`) && item.request().method() === "POST");
  await page.getByRole("button", { name: /Restart/ }).click();
  assert.equal((await (await response).json()).restart.state, "WAITING_STOP");
  return waitStatus(page, deploymentId, ["READY"]);
}

async function publicOffers() {
  const response = await fetch(`${PUBLIC_URL}/api/v1/public/offers`);
  assert.equal(response.status, 200);
  return (await response.json()).offers;
}

async function waitOfferAvailable(offerId, minimumCount, timeoutMs = 90_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const offers = await publicOffers();
    const current = offers.find((offer) => offer.id === offerId);
    if (current?.deployable && current.available_count >= minimumCount) {
      return current;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`offer ${offerId} did not restore ${minimumCount} available GPUs`);
}

async function quoteFor(offerId, templateId, count, storageGb) {
  const url = `${PUBLIC_URL}/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(offerId)}&template_id=${encodeURIComponent(templateId)}&gpu_count=${count}&storage_gb=${storageGb}`;
  const response = await fetch(url);
  assert.equal(response.status, 200, `quote failed: ${url}`);
  return response.json();
}

async function topupViaUi(page, amount) {
  await page.goto(`${PUBLIC_URL}/dashboard/billing`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Usage & billing" }).waitFor();
  const before = await sessionFetch(page, "/api/v1/billing/summary");
  assert.equal(before.status, 200);
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/billing/topup") &&
      response.request().method() === "POST",
  );
  await page.getByRole("button", { name: `+$${amount.toFixed(2)}` }).click();
  const response = await responsePromise;
  assert.equal(response.status(), 201);
  await page.waitForTimeout(300);
  const after = await sessionFetch(page, "/api/v1/billing/summary");
  assert.equal(after.status, 200);
  assert.ok(after.payload.balance_usd >= before.payload.balance_usd + amount - 0.0001);
  return { before: before.payload.balance_usd, after: after.payload.balance_usd };
}

async function deployFromBrowser(
  page,
  offer,
  templateName,
  deploymentName,
  gpuCount,
  extraStorageGb = 0,
  onStage = null,
) {
  const templatesResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/public/templates") &&
      response.url().includes(`gpu_count=${gpuCount}`) &&
      response.status() === 200,
  );
  await page.goto(
    `${PUBLIC_URL}/deploy?offer=${encodeURIComponent(offer.id)}&count=${gpuCount}`,
    { waitUntil: "domcontentloaded", timeout: 30_000 },
  );
  await templatesResponse;
  await page.locator(".quantity-picker button.active").filter({ hasText: new RegExp(`^${gpuCount}$`) }).waitFor();
  await page.getByRole("button", { name: "Continue" }).click();
  const option = page.locator(".template-option:not([disabled])").filter({ hasText: templateName });
  await option.waitFor({ timeout: 30_000 });
  await option.click();
  if (onStage) await onStage("template", page);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator(".included-package-grid").waitFor({ timeout: 30_000 });
  const totalStorage = gpuCount * 20 + extraStorageGb;
  if (extraStorageGb > 0) {
    const input = page.locator('input[aria-label="Total local encrypted SSD value"]');
    const quoteResponse = page.waitForResponse(
      (response) =>
        response.url().includes("/api/v1/public/pricing/quote") &&
        response.url().includes(`storage_gb=${totalStorage}`) &&
        response.status() === 200,
    );
    await input.fill(String(totalStorage));
    await input.blur();
    await quoteResponse;
  }
  if (onStage) await onStage("resources", page);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator("#instance-name").waitFor({ timeout: 30_000 });
  await page.locator("#instance-name").fill(deploymentName);
  assert.equal(await page.locator("#instance-key").inputValue(), "browser-only");
  if (onStage) await onStage("review", page);
  await page.getByRole("button", { name: /Deploy through scheduler/ }).click();
  await page.waitForURL(/\/dashboard\/instances\/dep-/, { timeout: 60_000 });
  const deploymentId = decodeURIComponent(page.url().split("/").at(-1));
  rememberDeployment(page, deploymentId);
  return deploymentId;
}

async function attemptDeployExpectError(page, offer, templateName, deploymentName, gpuCount = 1) {
  const templatesResponse = page.waitForResponse(
    (response) => response.url().includes("/api/v1/public/templates") && response.url().includes(`gpu_count=${gpuCount}`),
  );
  await page.goto(`${PUBLIC_URL}/deploy?offer=${encodeURIComponent(offer.id)}&count=${gpuCount}`, { waitUntil: "domcontentloaded" });
  await templatesResponse;
  await page.locator(".quantity-picker button.active").waitFor();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator(".template-option:not([disabled])").filter({ hasText: templateName }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator(".included-package-grid").waitFor();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator("#instance-name").fill(deploymentName);
  await page.getByRole("button", { name: /Deploy through scheduler/ }).click();
  await page.locator(".form-error").waitFor({ timeout: 30_000 });
  return page.locator(".form-error").innerText();
}

async function clickWorkspaceAction(page, name) {
  const grantResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      response.url().endsWith("/workspace/grants"),
  );
  const popupPromise = page.waitForEvent("popup", { timeout: 30_000 });
  await page.getByRole("button", { name }).click();
  const [popup, response] = await Promise.all([popupPromise, grantResponse]);
  assert.equal(response.status(), 201);
  return popup;
}

async function waitGatewayNavigation(popup, prefix) {
  await popup.waitForURL((url) => url.pathname.startsWith(prefix), {
    timeout: 30_000,
    waitUntil: "domcontentloaded",
  });
}

async function terminalCommand(popup, command) {
  const input = popup.locator(".terminal-pane.active .xterm-helper-textarea");
  await input.focus();
  await popup.keyboard.insertText(command);
  await popup.keyboard.press("Enter");
}

async function gatewayFetch(page, pathname) {
  return page.evaluate(async (pathname) => {
    const response = await fetch(pathname, { credentials: "same-origin" });
    const type = response.headers.get("content-type") ?? "";
    return {
      status: response.status,
      payload: type.includes("application/json") ? await response.json().catch(() => ({})) : await response.text(),
    };
  }, pathname);
}

async function waitForFile(filePage, deploymentId, filePath, timeoutMs = 90_000) {
  const deadline = Date.now() + timeoutMs;
  const parent = filePath.slice(0, filePath.lastIndexOf("/")) || "/";
  const name = filePath.slice(filePath.lastIndexOf("/") + 1);
  while (Date.now() < deadline) {
    const result = await gatewayFetch(
      filePage,
      `/w/${deploymentId}/files/api/list?path=${encodeURIComponent(parent)}`,
    );
    if (result.status === 200 && result.payload.entries?.some((entry) => entry.name === name)) return;
    await filePage.waitForTimeout(250);
  }
  throw new Error(`file did not appear: ${filePath}`);
}

async function waitForFileText(filePage, deploymentId, filePath, predicate, timeoutMs = 120_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const result = await gatewayFetch(
      filePage,
      `/w/${deploymentId}/files/api/download?path=${encodeURIComponent(filePath)}`,
    );
    if (result.status === 200 && predicate(String(result.payload))) return;
    await filePage.waitForTimeout(300);
  }
  throw new Error(`file content did not reach expected state: ${filePath}`);
}

async function uploadThroughUi(filePage, filename, localPath) {
  await filePage.locator('input[type="file"]').setInputFiles(localPath);
  const row = filePage.locator(".transfer-row", { hasText: filename });
  await row.waitFor({ timeout: 30_000 });
  await row.getByText("Upload complete").waitFor({ timeout: 90_000 });
  await filePage.reload({ waitUntil: "domcontentloaded" });
  await filePage.getByText(filename).first().waitFor();
}

async function downloadThroughUi(filePage, filename) {
  const downloadPromise = filePage.waitForEvent("download");
  await filePage.getByRole("button", { name: `Download ${filename}` }).click();
  const download = await downloadPromise;
  const output = path.join(workDir, `${crypto.randomUUID()}-${filename}`);
  await download.saveAs(output);
  return output;
}

async function openFileManager(page, deploymentId) {
  const popup = await clickWorkspaceAction(page, /File Manager/);
  await waitGatewayNavigation(popup, `/w/${deploymentId}/files`);
  await popup.getByRole("heading", { name: "File Manager" }).waitFor();
  await popup.locator(".storage-meter").waitFor();
  return popup;
}

async function openTerminal(page, deploymentId) {
  const popup = await clickWorkspaceAction(page, /Open Terminal/);
  await waitGatewayNavigation(popup, `/w/${deploymentId}/terminal`);
  await popup.locator(".connection-state.connected").waitFor({ timeout: 30_000 });
  return popup;
}

async function setTheme(page, theme) {
  const current = await page.locator("html").getAttribute("data-theme");
  if (current !== theme) {
    await page.getByRole("button", { name: `Use ${theme} mode` }).click();
    await page.waitForTimeout(100);
  }
}

async function screenshot(page, name, fullPage = false) {
  await page.evaluate(() => window.scrollTo(0, 0));
  const output = path.join(screenshotDir, `${name}.png`);
  try {
    await page.screenshot({
      path: output,
      fullPage,
      animations: "disabled",
      timeout: 15_000,
    });
  } catch {
    try {
      await page.waitForTimeout(300);
      await page.screenshot({
        path: output,
        fullPage: false,
        animations: "disabled",
        timeout: 20_000,
      });
    } catch {
      console.error(`SCREENSHOT_RETRY_LATER ${name}`);
    }
  }
}

function dockerMiningSnapshot() {
  if (process.env.CORESOME_SKIP_DOCKER_SNAPSHOT === "1") return {};
  const output = execFileSync("docker", ["ps", "--format", "{{.ID}}|{{.Names}}"], { encoding: "utf8" });
  return Object.fromEntries(
    output
      .trim()
      .split("\n")
      .filter((line) => line.includes("coresome-pearl-"))
      .map((line) => {
        const [id, name] = line.split("|");
        return [name, id];
      }),
  );
}

async function terminateThroughUi(page, deploymentId) {
  await page.goto(`${PUBLIC_URL}/dashboard/instances/${encodeURIComponent(deploymentId)}`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Terminate", exact: true }).click();
  await page.locator(".confirm-check input").check();
  await page.locator("#terminate-name").fill(await page.locator(".instance-title-row h1").innerText());
  await page.getByRole("button", { name: "Terminate permanently" }).click();
  const result = await waitStatus(page, deploymentId, ["TERMINATED"]);
  cleanupDeployments.delete(deploymentId);
  return result;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});
const contextA = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
const contextB = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
const contextZero = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const contextAdmin = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
for (const context of [contextA, contextB, contextZero]) {
  await context.addInitScript(() => {
    try {
      Object.defineProperty(window, "showSaveFilePicker", {
        value: undefined,
        configurable: true,
      });
    } catch {
      // Standard attachment downloads remain available.
    }
  });
}
const pageA = await contextA.newPage();
const pageB = await contextB.newPage();
const pageZero = await contextZero.newPage();
const pageAdmin = await contextAdmin.newPage();

try {
  const offers = await publicOffers();
  assert.equal(offers.reduce((sum, offer) => sum + offer.available_count, 0), 17);
  assert.deepEqual(
    offers.map((offer) => offer.location).sort(),
    ["Bistrița, Romania", "Bistrița, Romania", "Bistrița, Romania", "Bistrița, Romania", "Năsăud, Romania"].sort(),
  );
  const offer4080 = offers.find((offer) => offer.model === "NVIDIA GeForce RTX 4080" && offer.deployable && offer.available_count >= 1);
  const offer5080 = offers.find((offer) => offer.model === "NVIDIA GeForce RTX 5080" && offer.location === "Bistrița, Romania" && offer.available_count >= 2);
  const offer4090 = offers.find((offer) => offer.model === "NVIDIA GeForce RTX 4090" && offer.location === "Bistrița, Romania" && offer.available_count >= 4);
  assert.ok(offer4080 && offer5080 && offer4090, "qualified 1/2/4-GPU offers must be available");

  await login(pageA, PUBLIC_URL, accountA);
  await login(pageB, PUBLIC_URL, accountB);
  await login(pageZero, PUBLIC_URL, accountZero);
  await login(pageAdmin, PRIVATE_URL, accountAdmin);

  // Scenario A: first-time browser-only single GPU.
  if (startAt === "A") {
  const topupA = await topupViaUi(pageA, 10);
  const deploymentA = await deployFromBrowser(
    pageA,
    offer4080,
    "PyTorch + CUDA",
    `phase3a-a-${Date.now()}`,
    1,
  );
  const readyA = await waitStatus(pageA, deploymentA, ["READY"]);
  assert.equal(readyA.ssh, null);
  assert.equal(readyA.workspace.available, true);
  assert.equal(readyA.resources.vcpus, 8);
  assert.equal(readyA.resources.memory_mb, 16384);
  assert.equal(readyA.resources.storage_gb, 20);
  const metricsA = await sessionFetch(pageA, `/api/v1/instances/${deploymentA}/metrics`);
  assert.equal(metricsA.status, 200);
  assert.equal(metricsA.payload.gpu.length, 1);
  assert.equal(metricsA.payload.limits.vcpus, 8);
  assert.equal(metricsA.payload.limits.memory_mb, 16384);

  const fileA = await openFileManager(pageA, deploymentA);
  const inputText = Buffer.from("phase3a single-gpu file integrity\n", "utf8");
  const inputPath = writeWorkFile("phase3a-a-input.txt", inputText);
  await uploadThroughUi(fileA, "phase3a-a-input.txt", inputPath);
  const downloadedA = await downloadThroughUi(fileA, "phase3a-a-input.txt");
  assert.equal(sha256File(downloadedA), sha256File(inputPath));

  const scriptA = [
    "import json, subprocess, torch",
    "devices = [line for line in subprocess.check_output(['nvidia-smi', '-L'], text=True).splitlines() if line.strip()]",
    "assert len(devices) == 1",
    "assert torch.cuda.is_available() and torch.cuda.device_count() == 1",
    "a = torch.randn((2048, 2048), device='cuda', dtype=torch.float16)",
    "b = torch.randn((2048, 2048), device='cuda', dtype=torch.float16)",
    "c = a @ b",
    "torch.cuda.synchronize()",
    "print(json.dumps({'ok': True, 'torch': torch.__version__, 'cuda': torch.version.cuda, 'devices': len(devices), 'sample': float(c[0, 0])}))",
  ].join("\n");
  const scriptAPath = writeWorkFile("phase3a_a.py", scriptA);
  await uploadThroughUi(fileA, "phase3a_a.py", scriptAPath);
  const terminalA = await openTerminal(pageA, deploymentA);
  await terminalCommand(terminalA, "cd /workspace && python3 phase3a_a.py > phase3a-a-result.txt 2>&1; printf 'EXIT:%s\\n' \"$?\" >> phase3a-a-result.txt");
  await waitForFile(fileA, deploymentA, "/phase3a-a-result.txt");
  await waitForFileText(fileA, deploymentA, "/phase3a-a-result.txt", (text) => text.includes("EXIT:0") && text.includes('"ok": true'));
  await fileA.reload({ waitUntil: "domcontentloaded" });
  const resultA = await downloadThroughUi(fileA, "phase3a-a-result.txt");
  const resultAText = fs.readFileSync(resultA, "utf8");
  assert.match(resultAText, /"ok": true/);
  assert.match(resultAText, /EXIT:0/);
  await terminalCommand(terminalA, "clear; python3 -c \"import torch; print('CUDA devices:', torch.cuda.device_count(), 'PyTorch', torch.__version__)\"");
  await terminalA.waitForTimeout(500);
  await screenshot(terminalA, "web-terminal-dark-1440");
  await screenshot(fileA, "file-manager-dark-1440");
  await terminalA.close();
  await fileA.close();

  await pageA.getByRole("button", { name: /Stop/ }).click();
  await waitStatus(pageA, deploymentA, ["STOPPED"]);
  const stoppedBillingA = await sessionFetch(pageA, "/api/v1/billing/summary");
  assert.ok(stoppedBillingA.payload.current_spending_rate_usd > 0);
  assert.ok(stoppedBillingA.payload.usage.some((item) => item.charge_kind === "STOPPED_RESERVATION"));
  await pageA.getByRole("button", { name: /Start/ }).click();
  await waitStatus(pageA, deploymentA, ["READY"]);
  const fileAfterStart = await openFileManager(pageA, deploymentA);
  await fileAfterStart.getByText("phase3a-a-result.txt").first().waitFor();
  await fileAfterStart.close();
  await restartAndWait(pageA, deploymentA);
  const fileAfterRestart = await openFileManager(pageA, deploymentA);
  await fileAfterRestart.getByText("phase3a-a-result.txt").first().waitFor();
  await fileAfterRestart.close();
  await terminateThroughUi(pageA, deploymentA);
  summary.scenarios.first_time = {
    topup_before: topupA.before,
    topup_after: topupA.after,
    resources: readyA.resources,
    browser_only: true,
    cuda_ok: true,
    file_round_trip: true,
    stop_start_restart_persistence: true,
    terminated: true,
  };
  }

  // Scenario B: two RTX 5080s, additional SSD, monitoring, inference.
  if (startAt === "A" || startAt === "B") {
  const expectedQuoteB = await quoteFor(offer5080.id, "pytorch-cuda", 2, 50);
  let capturedStages = 0;
  const deploymentB = await deployFromBrowser(
    pageA,
    offer5080,
    "PyTorch + CUDA",
    `phase3a-b-${Date.now()}`,
    2,
    10,
    async (stage, page) => {
      capturedStages += 1;
      await setTheme(page, "dark");
      await screenshot(page, `deploy-${stage}-dark-1440`);
    },
  );
  assert.equal(capturedStages, 3);
  const readyB = await waitStatus(pageA, deploymentB, ["READY"]);
  assert.equal(readyB.resources.vcpus, 16);
  assert.equal(readyB.resources.memory_mb, 32768);
  assert.equal(readyB.resources.storage_gb, 50);
  assert.equal(readyB.pricing.configuration.additional_storage_gib, 10);
  assert.ok(Math.abs(readyB.hourly_estimate_usd - expectedQuoteB.totals.per_hour_usd) < 1e-8);
  const metricsB = await sessionFetch(pageA, `/api/v1/instances/${deploymentB}/metrics`);
  assert.equal(metricsB.payload.gpu.length, 2);

  await pageA.goto(`${PUBLIC_URL}/dashboard/instances/${deploymentB}`, { waitUntil: "domcontentloaded" });
  await pageA.locator(".workspace-card").waitFor();
  for (const width of [390, 1440]) {
    await pageA.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
    await pageA.goto(`${PUBLIC_URL}/dashboard`, { waitUntil: "domcontentloaded" });
    await pageA.getByRole("heading", { name: /Welcome back/ }).waitFor();
    await setTheme(pageA, "dark");
    await screenshot(pageA, `dashboard-overview-dark-${width}`);
    if (width === 1440) {
      await setTheme(pageA, "light");
      await screenshot(pageA, "dashboard-overview-light-1440");
      await setTheme(pageA, "dark");
    }
    for (const [route, name] of [
      ["/dashboard/instances", "instances"],
      ["/gpus", "gpu-cloud"],
      ["/dashboard/billing", "billing"],
      ["/dashboard/security", "security"],
      [`/dashboard/instances/${deploymentB}`, "instance"],
    ]) {
      await pageA.goto(`${PUBLIC_URL}${route}`, { waitUntil: "domcontentloaded" });
      await pageA.locator("main").first().waitFor();
      await pageA.waitForTimeout(150);
      await screenshot(pageA, `${name}-dark-${width}`);
    }
  }
  await pageA.setViewportSize({ width: 1440, height: 1000 });
  await pageA.goto(`${PUBLIC_URL}/dashboard/instances/${deploymentB}`, { waitUntil: "domcontentloaded" });
  await pageA.locator(".workspace-card").waitFor();
  await setTheme(pageA, "dark");
  const fileB = await openFileManager(pageA, deploymentB);
  await screenshot(fileB, "file-manager-dark-1440");

  const scriptB = [
    "from concurrent.futures import ThreadPoolExecutor",
    "import json, subprocess, torch",
    "lines = [x for x in subprocess.check_output(['nvidia-smi','-L'], text=True).splitlines() if x.strip()]",
    "assert len(lines) == 2",
    "def work(index):",
    "    torch.cuda.set_device(index)",
    "    a = torch.randn((2048,2048), device=f'cuda:{index}', dtype=torch.float16)",
    "    b = torch.randn((2048,2048), device=f'cuda:{index}', dtype=torch.float16)",
    "    c = a @ b",
    "    torch.cuda.synchronize(index)",
    "    return float(c[0,0])",
    "with ThreadPoolExecutor(max_workers=2) as pool:",
    "    values = list(pool.map(work, [0,1]))",
    "print(json.dumps({'ok': True, 'devices': 2, 'values': values}))",
  ].join("\n");
  const scriptBPath = writeWorkFile("phase3a_b.py", scriptB);
  await uploadThroughUi(fileB, "phase3a_b.py", scriptBPath);
  const terminalB = await openTerminal(pageA, deploymentB);
  await terminalCommand(terminalB, "cd /workspace && python3 phase3a_b.py > phase3a-b-result.txt 2>&1; printf 'EXIT:%s\\n' \"$?\" >> phase3a-b-result.txt");
  await waitForFile(fileB, deploymentB, "/phase3a-b-result.txt");
  await waitForFileText(fileB, deploymentB, "/phase3a-b-result.txt", (text) => text.includes("EXIT:0") && text.includes('"devices": 2'));

  // Real monitoring while both GPUs execute a bounded workload.
  for (const index of [0, 1]) {
    await terminalCommand(
      terminalB,
      `nohup python3 -c 'import time,torch; d=torch.device("cuda:${index}"); a=torch.randn((4096,4096),device=d,dtype=torch.float16); b=torch.randn((4096,4096),device=d,dtype=torch.float16); torch.cuda.synchronize(); end=time.time()+25; exec("while time.time()<end:\\n    (a@b).sum()\\n    torch.cuda.synchronize()")' >/dev/null 2>&1 &`,
    );
  }
  let observed = null;
  for (let attempt = 0; attempt < 30; attempt += 1) {
    await pageA.waitForTimeout(1500);
    const current = await sessionFetch(pageA, `/api/v1/instances/${deploymentB}/metrics`);
    if (current.status === 200 && current.payload.gpu.length === 2) {
      const live = current.payload.gpu;
      if (live.some((gpu) => (gpu.vram_used_mb ?? 0) > 256 || (gpu.utilization_percent ?? 0) > 0)) {
        observed = live;
        break;
      }
    }
  }
  assert.ok(observed, "GPU monitoring did not report workload evidence");
  summary.scenarios.multi_gpu_5080 = {
    resources: readyB.resources,
    additional_storage_gib: 10,
    hourly_rate_usd: readyB.hourly_estimate_usd,
    exact_gpu_count: 2,
    simultaneous_cuda: true,
    monitoring: observed.map((gpu) => ({
      utilization_status: gpu.utilization_status,
      utilization_percent: gpu.utilization_percent,
      vram_used_mb: gpu.vram_used_mb,
      power_draw_w: gpu.power_draw_w,
    })),
  };

  // Public Qwen inference using both allocated GPUs.
  const qwenCommand =
    "cd /workspace && HF_HOME=/workspace/.cache/huggingface /opt/coresome/examples/multigpu_chat.py " +
    "--model Qwen/Qwen2.5-7B-Instruct --revision a09a35458c702b33eeacc393d103063234e8bc28 " +
    "--max-new-tokens 16 > phase3a-qwen.log 2>&1; printf 'EXIT:%s\\n' \"$?\" >> phase3a-qwen.log";
  await terminalCommand(terminalB, qwenCommand);
  await waitForFile(fileB, deploymentB, "/phase3a-qwen.log", 900_000);
  await waitForFileText(fileB, deploymentB, "/phase3a-qwen.log", (text) => text.includes("EXIT:0"), 900_000);
  await fileB.reload({ waitUntil: "domcontentloaded" });
  await fileB.getByText("phase3a-qwen.log").first().waitFor();
  const qwenDownload = await downloadThroughUi(fileB, "phase3a-qwen.log");
  const qwenText = fs.readFileSync(qwenDownload, "utf8");
  const qwenStart = qwenText.lastIndexOf("\n{");
  assert.ok(qwenStart >= 0, "Qwen output did not contain JSON summary");
  const qwenJson = qwenText.slice(qwenStart + 1, qwenText.lastIndexOf("EXIT:"));
  const qwen = JSON.parse(qwenJson);
  assert.ok(qwen.generated_output_tokens > 0);
  assert.ok(qwen.model_vram_allocated_mib["0"] > 512);
  assert.ok(qwen.model_vram_allocated_mib["1"] > 512);
  summary.scenarios.multi_gpu_5080.inference = {
    model: qwen.model,
    generated_output_tokens: qwen.generated_output_tokens,
    tokens_per_second: Number(qwen.tokens_per_second.toFixed(2)),
  };

  // Stop preserves extra SSD charges and files; start restores the same resources.
  await pageA.goto(`${PUBLIC_URL}/dashboard/instances/${deploymentB}`, { waitUntil: "domcontentloaded" });
  await pageA.getByRole("button", { name: /Stop/ }).click();
  await waitStatus(pageA, deploymentB, ["STOPPED"]);
  const stoppedBillingB = await sessionFetch(pageA, "/api/v1/billing/summary");
  assert.ok(Math.abs(stoppedBillingB.payload.current_spending_rate_usd - expectedQuoteB.stopped_totals.per_hour_usd) < 1e-7);
  await pageA.getByRole("button", { name: /Start/ }).click();
  await waitStatus(pageA, deploymentB, ["READY"]);
  const fileBAfter = await openFileManager(pageA, deploymentB);
  await fileBAfter.getByText("phase3a-b-result.txt").first().waitFor();
  await fileBAfter.close();
  await terminateThroughUi(pageA, deploymentB);
  summary.scenarios.multi_gpu_5080.stopped_storage_charged = true;
  summary.scenarios.multi_gpu_5080.cleaned_up = true;
  }

  // Scenario C: four-GPU CUDA, exact qualification limits, and NCCL where qualified.
  if (startAt === "A" || startAt === "B" || startAt === "C") {
  const miningBeforeC = dockerMiningSnapshot();
  const quarantinedContainer = miningBeforeC["coresome-pearl-4d894d9b"];
  const templatesAtFour = await (
    await fetch(
      `${PUBLIC_URL}/api/v1/public/templates?offer_id=${encodeURIComponent(offer4090.id)}&gpu_count=4`,
    )
  ).json();
  const pytorchAtFour = templatesAtFour.templates.find((item) => item.id === "pytorch-cuda");
  assert.equal(pytorchAtFour.compatible, false, "four-GPU PyTorch must not be widened without qualification");
  const ubuntuAtFour = templatesAtFour.templates.find((item) => item.id === "ubuntu-cuda");
  assert.equal(ubuntuAtFour.compatible, true, "four-GPU Ubuntu + CUDA must be qualified");
  const deploymentC = await deployFromBrowser(
    pageA,
    offer4090,
    "Ubuntu + CUDA",
    `phase3a-c-${Date.now()}`,
    4,
  );
  const readyC = await waitStatus(pageA, deploymentC, ["READY"]);
  assert.equal(readyC.resources.vcpus, 32);
  assert.equal(readyC.resources.memory_mb, 98304);
  assert.equal(readyC.resources.storage_gb, 80);
  const miningDuringC = dockerMiningSnapshot();
  assert.equal(miningDuringC["coresome-pearl-4d894d9b"], quarantinedContainer);
  const fileC = await openFileManager(pageA, deploymentC);
  const terminalC = await openTerminal(pageA, deploymentC);
  await terminalCommand(terminalC, "nvidia-smi --query-gpu=uuid --format=csv,noheader > /workspace/phase3a-c-gpus.txt; python3 /opt/coresome/cuda_probe.py > /workspace/phase3a-c-cuda.json 2>&1; printf 'EXIT:%s\\n' \"$?\" >> /workspace/phase3a-c-cuda.json");
  await waitForFile(fileC, deploymentC, "/phase3a-c-cuda.json", 180_000);
  await waitForFileText(fileC, deploymentC, "/phase3a-c-cuda.json", (text) => text.includes('"cuda_driver_ok": true') && text.includes("EXIT:0"), 180_000);
  const gpuListC = await gatewayFetch(fileC, `/w/${deploymentC}/files/api/download?path=${encodeURIComponent("/phase3a-c-gpus.txt")}`);
  assert.equal(gpuListC.status, 200);
  const cudaUuids = String(gpuListC.payload).trim().split("\n").filter(Boolean);
  assert.equal(cudaUuids.length, 4);
  assert.equal(cudaUuids.some((line) => line.includes("GPU-4d894d9b")), false);
  const cudaProbeDownload = await gatewayFetch(fileC, `/w/${deploymentC}/files/api/download?path=${encodeURIComponent("/phase3a-c-cuda.json")}`);
  const cudaProbeText = String(cudaProbeDownload.payload);
  const cudaProbe = JSON.parse(cudaProbeText.slice(0, cudaProbeText.lastIndexOf("EXIT:")));
  assert.equal(cudaProbe.devices.length, 4);
  assert.ok(cudaProbe.devices.every((device) => device.cuda_memcpy_ok));
  await terminateThroughUi(pageA, deploymentC);
  const miningAfterC = dockerMiningSnapshot();
  assert.equal(miningAfterC["coresome-pearl-4d894d9b"], quarantinedContainer);
  await waitOfferAvailable(offer4090.id, 3);

  // The current PyTorch template max is three GPUs. Validate NCCL at that exact qualified scope.
  const deploymentC3 = await deployFromBrowser(
    pageA,
    offer4090,
    "PyTorch + CUDA",
    `phase3a-c3-${Date.now()}`,
    3,
  );
  const readyC3 = await waitStatus(pageA, deploymentC3, ["READY"]);
  assert.equal(readyC3.resources.vcpus, 24);
  assert.equal(readyC3.resources.memory_mb, 73728);
  assert.equal(readyC3.resources.storage_gb, 60);
  const miningDuringC3 = dockerMiningSnapshot();
  assert.equal(miningDuringC3["coresome-pearl-4d894d9b"], quarantinedContainer);
  const fileC3 = await openFileManager(pageA, deploymentC3);
  const ncclScript = [
    "import os, torch, torch.distributed as dist",
    "from torch.nn.parallel import DistributedDataParallel as DDP",
    "rank=int(os.environ['RANK']); world=int(os.environ['WORLD_SIZE'])",
    "torch.cuda.set_device(rank)",
    "dist.init_process_group('nccl', rank=rank, world_size=world)",
    "value=torch.full((1024,), float(rank+1), device=f'cuda:{rank}')",
    "dist.all_reduce(value, op=dist.ReduceOp.SUM)",
    "assert float(value[0]) == 6.0",
    "model=DDP(torch.nn.Linear(64,64,device=f'cuda:{rank}'), device_ids=[rank])",
    "out=model(torch.ones((8,64),device=f'cuda:{rank}'))",
    "loss=out.square().mean(); loss.backward()",
    "dist.barrier()",
    "if rank == 0: print('PHASE3A_NCCL_OK', world, torch.cuda.device_count(), torch.__version__)",
    "dist.destroy_process_group()",
  ].join("\n");
  const ncclPath = writeWorkFile("phase3a_nccl3.py", ncclScript);
  await uploadThroughUi(fileC3, "phase3a_nccl3.py", ncclPath);
  const terminalC3 = await openTerminal(pageA, deploymentC3);
  await terminalCommand(terminalC3, "cd /workspace && torchrun --standalone --nproc_per_node=3 phase3a_nccl3.py > phase3a-c3-nccl.txt 2>&1; printf 'EXIT:%s\\n' \"$?\" >> phase3a-c3-nccl.txt");
  await waitForFile(fileC3, deploymentC3, "/phase3a-c3-nccl.txt", 180_000);
  await waitForFileText(fileC3, deploymentC3, "/phase3a-c3-nccl.txt", (text) => text.includes("PHASE3A_NCCL_OK") && text.includes("EXIT:0"), 180_000);
  await terminateThroughUi(pageA, deploymentC3);
  const miningAfterC3 = dockerMiningSnapshot();
  assert.equal(miningAfterC3["coresome-pearl-4d894d9b"], quarantinedContainer);
  summary.scenarios.four_gpu_4090 = {
    resources: readyC.resources,
    four_gpu_cuda: true,
    four_gpu_pytorch_qualified: false,
    four_gpu_pytorch_reason: pytorchAtFour.disabled_reason,
    three_gpu_pytorch_nccl_all_reduce: true,
    three_gpu_pytorch_nccl_ddp: true,
    quarantined_gpu_excluded: true,
    fifth_mining_container_preserved: true,
    cleaned_up: true,
  };
  }

  // Scenario D and E: concurrent customers, isolation, support workflow.
  if (startAt !== "F") {
  const quoteD = await quoteFor(offer4090.id, "pytorch-cuda", 1, 20);
  const quoteD3 = await quoteFor(offer4090.id, "pytorch-cuda", 3, 60);
  const payloadFor = (name, quote = quoteD, gpuCount = 1, storageGb = 20) => ({
    name,
    offer_id: offer4090.id,
    template_id: "pytorch-cuda",
    gpu_count: gpuCount,
    storage_gb: storageGb,
    ssh_key_id: "",
    expected_pricing_version: quote.pricing_version,
    expected_policy_version: quote.policy_version,
    expected_hourly_usd: quote.totals.per_hour_usd,
    env: {},
  });
  const initialA = { key: `phase3a-d-a-${Date.now()}`, name: `phase3a-d-a-${Date.now()}` };
  const initialB = { key: `phase3a-d-b-${Date.now()}`, name: `phase3a-d-b-${Date.now()}` };
  const concurrent = await Promise.all([
    sessionFetch(pageA, "/api/v1/instances", { method: "POST", headers: { "Idempotency-Key": initialA.key }, body: payloadFor(initialA.name, quoteD) }),
    sessionFetch(pageB, "/api/v1/instances", { method: "POST", headers: { "Idempotency-Key": initialB.key }, body: payloadFor(initialB.name, quoteD) }),
  ]);
  let atomicConflicts = 0;
  async function acceptOrRetry(page, initial, result, suffix) {
    if (result.status === 202) {
      return { id: result.payload.id, ...initial, quote: quoteD };
    }
    assert.equal(result.status, 409, result.payload.message ?? "unexpected deployment response");
    atomicConflicts += 1;
    const refreshed = await quoteFor(offer4090.id, "pytorch-cuda", 1, 20);
    const retry = {
      key: `${initial.key}-retry-${suffix}`,
      name: `${initial.name}-retry-${suffix}`,
    };
    const response = await sessionFetch(page, "/api/v1/instances", {
      method: "POST",
      headers: { "Idempotency-Key": retry.key },
      body: payloadFor(retry.name, refreshed),
    });
    assert.equal(response.status, 202, response.payload.message ?? "refreshed deployment rejected");
    return { id: response.payload.id, ...retry, quote: refreshed };
  }
  const acceptedA = await acceptOrRetry(pageA, initialA, concurrent[0], "a");
  const acceptedB = await acceptOrRetry(pageB, initialB, concurrent[1], "b");
  const deploymentDA = acceptedA.id;
  const deploymentDB = acceptedB.id;
  rememberDeployment(pageA, deploymentDA);
  rememberDeployment(pageB, deploymentDB);
  assert.notEqual(deploymentDA, deploymentDB);
  const duplicate = await sessionFetch(pageA, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": acceptedA.key },
    body: payloadFor(acceptedA.name, acceptedA.quote),
  });
  assert.equal(duplicate.status, 202);
  assert.equal(duplicate.payload.id, deploymentDA);
  const readyDA = await waitStatus(pageA, deploymentDA, ["READY"]);
  const readyDB = await waitStatus(pageB, deploymentDB, ["READY"]);
  const listA = await sessionFetch(pageA, "/api/v1/instances");
  const listB = await sessionFetch(pageB, "/api/v1/instances");
  assert.ok(listA.payload.instances.some((item) => item.id === deploymentDA));
  assert.equal(listA.payload.instances.some((item) => item.id === deploymentDB), false);
  assert.ok(listB.payload.instances.some((item) => item.id === deploymentDB));
  assert.equal(listB.payload.instances.some((item) => item.id === deploymentDA), false);
  assert.equal((await sessionFetch(pageB, `/api/v1/instances/${deploymentDA}`)).status, 404);
  assert.equal((await sessionFetch(pageB, `/api/v1/instances/${deploymentDA}/workspace/grants`, { method: "POST", body: { tool: "terminal" } })).status, 404);
  const overAllocate = await sessionFetch(pageB, "/api/v1/instances", {
    method: "POST",
    headers: { "Idempotency-Key": `phase3a-d-over-${Date.now()}` },
    body: payloadFor(`phase3a-d-over-${Date.now()}`, quoteD3, 3, 60),
  });
  assert.ok([400, 409].includes(overAllocate.status));

  // Customer creates a real ticket associated with their live instance.
  await pageA.goto(`${PUBLIC_URL}/dashboard/support`, { waitUntil: "domcontentloaded" });
  await pageA.getByRole("button", { name: "New ticket" }).click();
  const subject = `Phase3A live support ${Date.now()}`;
  await pageA.locator("#support-subject").fill(subject);
  await pageA.locator("#support-category").selectOption("deployment_issue");
  await pageA.locator("#support-instance").selectOption(deploymentDA);
  await pageA.locator("#support-description").fill("Please confirm that this live test instance remains visible to my account.");
  await pageA.getByRole("button", { name: "Create ticket" }).click();
  await pageA.waitForURL(/\/dashboard\/support\/sup-/, { timeout: 30_000 });
  const ticketId = decodeURIComponent(pageA.url().split("/").at(-1));
  assert.equal((await sessionFetch(pageB, `/api/v1/support/tickets/${ticketId}`)).status, 404);
  assert.equal((await sessionFetch(pageB, `/api/v1/support/tickets/${ticketId}/messages`, { method: "POST", body: { body: "cross account attempt" } })).status, 404);
  await pageA.goto(`${PUBLIC_URL}/dashboard/support`, { waitUntil: "domcontentloaded" });
  await pageA.getByText(subject).waitFor();
  await screenshot(pageA, "support-list-dark-1440");

  await pageAdmin.goto(`${PRIVATE_URL}/admin?tab=support`, { waitUntil: "domcontentloaded" });
  await pageAdmin.getByRole("heading", { name: "Ticket queue" }).waitFor();
  await pageAdmin.getByRole("button", { name: new RegExp(subject) }).click();
  await pageAdmin.locator("#admin-support-reply").fill("We can confirm the test instance belongs to your account.");
  await pageAdmin.getByRole("button", { name: "Send reply" }).click();
  await pageAdmin.getByText("We can confirm the test instance belongs to your account.").waitFor();

  await pageA.goto(`${PUBLIC_URL}/dashboard`, { waitUntil: "domcontentloaded" });
  await pageA.getByRole("button", { name: /Notifications, 1 unread/ }).waitFor();
  await pageA.getByRole("button", { name: /Notifications, 1 unread/ }).click();
  await pageA.getByRole("link", { name: new RegExp(subject) }).click();
  await pageA.getByText("We can confirm the test instance belongs to your account.").waitFor();
  await screenshot(pageA, "support-conversation-dark-1440");
  await pageA.locator("#support-reply").fill("Confirmed. Please mark this ticket resolved.");
  await pageA.getByRole("button", { name: "Send reply" }).click();
  await pageA.getByText("Confirmed. Please mark this ticket resolved.").waitFor();

  await pageAdmin.reload({ waitUntil: "domcontentloaded" });
  await pageAdmin.getByRole("button", { name: new RegExp(subject) }).click();
  await pageAdmin.getByText("Confirmed. Please mark this ticket resolved.").waitFor();
  await pageAdmin.locator(".admin-support-controls select").selectOption("RESOLVED");
  await pageAdmin.getByRole("button", { name: "Save status" }).click();
  await pageAdmin.locator(".admin-support-detail .badge").filter({ hasText: "Resolved" }).waitFor();

  await pageA.reload({ waitUntil: "domcontentloaded" });
  await pageA.getByRole("button", { name: "Close ticket" }).click();
  await pageA.getByRole("dialog").getByRole("button", { name: "Close ticket" }).click();
  await pageA.getByText("Ticket closed", { exact: true }).waitFor();
  const closedReply = await sessionFetch(pageA, `/api/v1/support/tickets/${ticketId}/messages`, { method: "POST", body: { body: "after closure" } });
  assert.equal(closedReply.status, 409);

  await terminateThroughUi(pageA, deploymentDA);
  await terminateThroughUi(pageB, deploymentDB);
  summary.scenarios.concurrent_support = {
    concurrent_customers: 2,
    concurrent_gpu_each: 1,
    atomic_reservations: true,
    atomic_conflicts_rejected_then_retried: atomicConflicts,
    duplicate_idempotent: true,
    over_allocation_rejected: true,
    cross_account_instance_file_terminal_ticket_denied: true,
    support_unread_indicator: true,
    support_reply_and_close: true,
    cleaned_up: true,
  };
  }

  // Scenario F: insufficient balance and runtime exhaustion policy.
  const insufficient = await attemptDeployExpectError(pageZero, offer4080, "PyTorch + CUDA", `phase3a-zero-${Date.now()}`, 1);
  assert.match(insufficient.toLowerCase(), /simulated test balance|test credit/);

  const exhaustionDeployment = await deployFromBrowser(
    pageA,
    offer4080,
    "PyTorch + CUDA",
    `phase3a-f-${Date.now()}`,
    1,
  );
  const readyF = await waitStatus(pageA, exhaustionDeployment, ["READY"]);
  const billingF = await sessionFetch(pageA, "/api/v1/billing/summary");
  assert.ok(Math.abs(billingF.payload.current_spending_rate_usd - readyF.hourly_estimate_usd) < 1e-8);
  const adjustment = -(billingF.payload.balance_usd - 0.0001);
  const adjusted = await sessionFetch(pageAdmin, `/api/v1/admin/accounts/${accountA.user_id}/credit`, {
    method: "POST",
    body: { amount_usd: Number(adjustment.toFixed(6)), reason: "Phase 3A controlled balance exhaustion test" },
  });
  assert.equal(adjusted.status, 200);
  const exhausted = await waitStatus(pageA, exhaustionDeployment, ["STOPPED"], 120_000);
  assert.equal(exhausted.status, "STOPPED");
  const exhaustedBilling = await sessionFetch(pageA, "/api/v1/billing/summary");
  assert.ok(exhaustedBilling.payload.current_spending_rate_usd > 0);
  assert.ok(exhaustedBilling.payload.balance_usd - exhaustedBilling.payload.open_usage_usd <= 0);
  const overviewF = await sessionFetch(pageA, "/api/v1/dashboard");
  assert.ok(overviewF.payload.notifications.some((item) => /balance exhausted/i.test(item.title)));
  await topupViaUi(pageA, 25);
  await pageA.goto(`${PUBLIC_URL}/dashboard/instances/${exhaustionDeployment}`, { waitUntil: "domcontentloaded" });
  await pageA.getByRole("button", { name: /Start/ }).click();
  await waitStatus(pageA, exhaustionDeployment, ["READY"]);
  await terminateThroughUi(pageA, exhaustionDeployment);
  summary.scenarios.billing_lifecycle = {
    zero_balance_rejected: true,
    stopped_retains_resources_and_charges: true,
    balance_exhaustion_auto_stops_only: true,
    topup_ui_restored_credit: true,
    restart_after_topup: true,
    terminated_cleanly: true,
  };

  // Public marketing evidence with no authenticated session.
  const publicContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const publicPage = await publicContext.newPage();
  for (const theme of ["dark", "light"]) {
    await publicPage.goto(`${PUBLIC_URL}/`, { waitUntil: "domcontentloaded" });
    await publicPage.locator(".introduction h1").waitFor();
    await setTheme(publicPage, theme);
    await screenshot(publicPage, `homepage-${theme}-1440`, true);
    await publicPage.goto(`${PUBLIC_URL}/gpus`, { waitUntil: "domcontentloaded" });
    await publicPage.locator(".offer-line:not(.columns)").first().waitFor();
    await setTheme(publicPage, theme);
    await screenshot(publicPage, `gpu-cloud-${theme}-1440`, true);
  }
  await publicPage.setViewportSize({ width: 390, height: 844 });
  await publicPage.goto(`${PUBLIC_URL}/`, { waitUntil: "domcontentloaded" });
  await publicPage.locator(".introduction h1").waitFor();
  await setTheme(publicPage, "dark");
  await screenshot(publicPage, "homepage-mobile-dark-390", true);
  await publicContext.close();

  summary.finished_at = new Date().toISOString();
  fs.writeFileSync(path.join(workDir, "phase3a-live-summary.json"), JSON.stringify(summary, null, 2) + "\n", { mode: 0o600 });
  console.log(JSON.stringify(summary, null, 2));
} finally {
  for (const [deploymentId, ownerPage] of cleanupDeployments) {
    for (let attempt = 0; attempt < 5; attempt += 1) {
      try {
        await sessionFetch(ownerPage, `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`, {
          method: "POST",
          body: { acknowledge_data_loss: true },
        });
        await waitStatus(ownerPage, deploymentId, ["TERMINATED"], 180_000);
        break;
      } catch {
        await ownerPage.waitForTimeout(1500);
      }
    }
  }
  await contextA.close();
  await contextB.close();
  await contextZero.close();
  await contextAdmin.close();
  await browser.close();
}
