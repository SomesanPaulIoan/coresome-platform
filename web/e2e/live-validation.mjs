import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
import {
  execFileSync,
  spawnSync
} from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE_URL = process.env.CORESOME_E2E_URL ?? "http://100.119.169.43:8443";
const VPS_HOST = process.env.CORESOME_VPS_HOST ?? "100.119.169.43";
const VPS_KEY =
  process.env.CORESOME_VPS_SSH_KEY ??
  path.join(os.homedir(), ".ssh", "pcg-hostinger-edge-ed25519");
const VPS_KNOWN_HOSTS =
  process.env.CORESOME_VPS_KNOWN_HOSTS ??
  path.join(os.homedir(), ".ssh", "known_hosts");
const SCREENSHOT_DIR = path.resolve(
  process.env.CORESOME_SCREENSHOT_DIR ??
    path.join(
      path.dirname(fileURLToPath(import.meta.url)),
      "..",
      "..",
      "screenshots"
    )
);
const OWNER_EMAIL = "owner@coresome.test";
const CUSTOMER_A_EMAIL = "test.customer@coresome.test";
const CUSTOMER_B_EMAIL = "test.customer2@coresome.test";
const ZERO_BALANCE_EMAIL = "test.zero@coresome.test";
const QUARANTINED_RIG2_UUID =
  "GPU-4d894d9b-859c-f833-0513-6f42e8c491be";

for (const variable of [
  "CORESOME_E2E_OWNER_PASSWORD",
  "CORESOME_E2E_CUSTOMER_A_PASSWORD",
  "CORESOME_E2E_CUSTOMER_B_PASSWORD",
  "CORESOME_E2E_ZERO_PASSWORD"
]) {
  if (!process.env[variable]) {
    throw new Error(`Missing required environment variable: ${variable}`);
  }
}

fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "coresome-e2e-"));
const customerAKey = path.join(temporary, "customer-a-ed25519");
const customerBKey = path.join(temporary, "customer-b-ed25519");
const report = {
  started_at: new Date().toISOString(),
  base_url: BASE_URL,
  scenarios: {},
  screenshots: [],
  cleanup: {},
  success: false
};
const cleanupTargets = new Map();
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"]
});

function progress(message) {
  console.log(`[phase2b-e2e] ${message}`);
}

function generateKey(destination) {
  const result = spawnSync(
    "ssh-keygen",
    [
      "-q",
      "-t",
      "ed25519",
      "-N",
      "",
      "-C",
      "coresome-phase2b-e2e",
      "-f",
      destination
    ],
    { encoding: "utf8" }
  );
  assert.equal(result.status, 0, result.stderr);
}

function sshFile(args, input, timeout = 120_000) {
  const result = spawnSync(
    "ssh",
    [
      "-i",
      VPS_KEY,
      "-o",
      "IdentitiesOnly=yes",
      "-o",
      "BatchMode=yes",
      "-o",
      "StrictHostKeyChecking=yes",
      "-o",
      `UserKnownHostsFile=${VPS_KNOWN_HOSTS}`,
      `root@${VPS_HOST}`,
      ...args
    ],
    {
      input,
      encoding: "utf8",
      timeout,
      maxBuffer: 8 * 1024 * 1024
    }
  );
  assert.equal(
    result.status,
    0,
    `VPS command failed (${result.status}): ${result.stderr.slice(0, 500)}`
  );
  return result.stdout;
}

function controlLookupByName(name) {
  const python = `
import json, pathlib, ssl, urllib.request
ctx=ssl.create_default_context(cafile="/etc/coresome/pki/ca.crt")
ctx.check_hostname=False
token=pathlib.Path("/etc/coresome/admin.token").read_text().strip()
req=urllib.request.Request("https://127.0.0.2:29444/api/v1/overview", headers={"Authorization":"Bearer "+token})
overview=json.load(urllib.request.urlopen(req, context=ctx, timeout=15))
match=next((item for item in overview["instances"] if item["name"]==${JSON.stringify(name)}), None)
if match is None:
    raise SystemExit("instance not found")
print(json.dumps({
    "id": match["id"],
    "host_id": match["host_id"],
    "status": match["status"],
    "gpu_uuids": [gpu["gpu_uuid"] for gpu in match["gpus"]],
    "owner": match["owner"]
}))
`;
  return JSON.parse(sshFile(["python3", "-"], python));
}

function controlSummary() {
  const python = `
import json, pathlib, ssl, urllib.request
ctx=ssl.create_default_context(cafile="/etc/coresome/pki/ca.crt")
ctx.check_hostname=False
token=pathlib.Path("/etc/coresome/admin.token").read_text().strip()
req=urllib.request.Request("https://127.0.0.2:29444/api/v1/overview", headers={"Authorization":"Bearer "+token})
d=json.load(urllib.request.urlopen(req, context=ctx, timeout=15))
print(json.dumps({
    "summary": d["summary"],
    "hosts": [{"host_id": h["host_id"], "agent_version": h["agent_version"]} for h in d["hosts"]],
    "gpu_claims": sum(1 for g in d["gpus"] if g.get("instance_id"))
}))
`;
  return JSON.parse(sshFile(["python3", "-"], python));
}

function rig2Miners() {
  const result = spawnSync(
    "sudo",
    [
      "-n",
      "docker",
      "ps",
      "--format",
      "{{.Names}}|{{.ID}}"
    ],
    { encoding: "utf8", timeout: 20_000 }
  );
  assert.equal(result.status, 0, result.stderr);
  const map = new Map();
  for (const line of result.stdout.trim().split("\n")) {
    const [name, id] = line.split("|");
    if (name?.startsWith("coresome-pearl-")) map.set(name, id);
  }
  return map;
}

function targetMinerName(gpuUuid) {
  return (
    "coresome-pearl-" + gpuUuid.replace(/^GPU-/, "").slice(0, 8)
  );
}

function assertMinerIsolation(before, after, gpuUuids) {
  const targets = new Set(gpuUuids.map(targetMinerName));
  for (const [name, id] of before) {
    if (targets.has(name)) {
      assert.equal(after.has(name), false, `${name} should be stopped`);
    } else {
      assert.equal(
        after.get(name),
        id,
        `${name} container ID changed during allocation`
      );
    }
  }
}

function waitFor(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function stableGoto(page, url, options = {}) {
  let lastError;
  for (let attempt = 0; attempt < 5; attempt += 1) {
    try {
      await page.goto(url, options);
      return;
    } catch (error) {
      lastError = error;
      const message = String(error?.message ?? error);
      if (
        !/ERR_NETWORK_CHANGED|ERR_CONNECTION_RESET|ERR_ABORTED/.test(message) ||
        attempt === 4
      ) {
        throw error;
      }
      await waitFor(1_000 * (attempt + 1));
    }
  }
  throw lastError;
}

async function waitUntil(
  label,
  callback,
  timeoutMs = 120_000,
  intervalMs = 1_000
) {
  const deadline = Date.now() + timeoutMs;
  let last;
  while (Date.now() < deadline) {
    last = await callback();
    if (last) return last;
    await waitFor(intervalMs);
  }
  throw new Error(`Timed out waiting for ${label}; last=${JSON.stringify(last)}`);
}

async function screenshot(page, name, fullPage = true) {
  const destination = path.join(SCREENSHOT_DIR, `${name}.png`);
  await page.screenshot({ path: destination, fullPage });
  report.screenshots.push(path.basename(destination));
}

async function api(page, method, endpoint, body, idempotencyKey) {
  let lastError;
  for (let attempt = 0; attempt < 6; attempt += 1) {
    try {
      return await page.evaluate(
        async ({ method, endpoint, body, idempotencyKey }) => {
          const cookiePart = document.cookie
            .split(";")
            .map((part) => part.trim())
            .find((part) => part.startsWith("coresome_csrf="));
          const csrf = cookiePart
            ? decodeURIComponent(cookiePart.slice("coresome_csrf=".length))
            : "";
          const headers = { Accept: "application/json" };
          if (method !== "GET") headers["X-CSRF-Token"] = csrf;
          if (body !== undefined) headers["Content-Type"] = "application/json";
          if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
          const response = await fetch(endpoint, {
            method,
            headers,
            credentials: "same-origin",
            body: body === undefined ? undefined : JSON.stringify(body)
          });
          const json = await response.json().catch(() => null);
          return { status: response.status, json };
        },
        { method, endpoint, body, idempotencyKey }
      );
    } catch (error) {
      lastError = error;
      const message = String(error?.message ?? error);
      if (
        !/Failed to fetch|NetworkError|ERR_NETWORK_CHANGED/.test(message) ||
        attempt === 5
      ) {
        throw error;
      }
      await waitFor(750 * (attempt + 1));
    }
  }
  throw lastError;
}

async function pricingQuote(
  page,
  { offerId, templateId, gpuCount, storageGb }
) {
  const params = new URLSearchParams({
    offer_id: offerId,
    template_id: templateId,
    gpu_count: String(gpuCount),
    storage_gb: String(storageGb)
  });
  const response = await api(
    page,
    "GET",
    `/api/v1/public/pricing/quote?${params}`
  );
  assert.equal(response.status, 200, JSON.stringify(response.json));
  return response.json;
}

function withQuote(body, quote) {
  return {
    ...body,
    expected_pricing_version: quote.pricing_version,
    expected_policy_version: quote.policy_version,
    expected_hourly_usd: quote.totals.per_hour_usd
  };
}

async function login(email, password, viewport = { width: 1440, height: 1000 }) {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  let lastError;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      await stableGoto(page, `${BASE_URL}/login`, {
        waitUntil: "networkidle"
      });
      await page.locator("#auth-email").fill(email);
      await page.locator("#auth-password").fill(password);
      await page
        .getByRole("button", { name: "Sign in", exact: true })
        .click();
      await page.waitForURL("**/dashboard", { timeout: 15_000 });
      return { context, page };
    } catch (error) {
      lastError = error;
      if (attempt < 2) await waitFor(1_000 * (attempt + 1));
    }
  }
  await context.close();
  throw lastError;
}

async function addSshKey(page, name, publicKey) {
  await stableGoto(page, `${BASE_URL}/dashboard/ssh-keys`, {
    waitUntil: "networkidle"
  });
  if ((await page.getByText(name, { exact: true }).count()) > 0) return;
  await page.locator("#key-name").fill(name);
  await page.locator("#key-value").fill(publicKey);
  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/account/ssh-keys") &&
        response.request().method() === "POST"
    ),
    page.getByRole("button", { name: "Save public key" }).click()
  ]);
  await page.getByText(name, { exact: true }).waitFor({ timeout: 10_000 });
}

async function topUp(page) {
  await stableGoto(page, `${BASE_URL}/dashboard/billing`, {
    waitUntil: "networkidle"
  });
  await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/billing/topup") &&
        response.request().method() === "POST"
    ),
    page.getByRole("button", { name: "+$50.00", exact: true }).click()
  ]);
  await waitFor(1_000);
  const summary = await api(page, "GET", "/api/v1/billing/summary");
  assert.equal(summary.status, 200);
  assert.equal(summary.json.balance_usd >= 50, true);
  assert.equal(summary.json.simulated, true);
}

async function instance(page, deploymentId) {
  return api(
    page,
    "GET",
    `/api/v1/instances/${encodeURIComponent(deploymentId)}`
  );
}

async function waitStatus(page, deploymentId, statuses, timeoutMs = 180_000) {
  const expected = new Set(statuses);
  return waitUntil(
    `instance ${deploymentId} in ${[...expected].join(" or ")}`,
    async () => {
      const response = await instance(page, deploymentId);
      if (response.status === 200 && expected.has(response.json.status)) {
        return response.json;
      }
      return null;
    },
    timeoutMs,
    1_000
  );
}

async function directDeploy(page, body) {
  const idempotencyKey = crypto.randomUUID();
  const response = await api(
    page,
    "POST",
    "/api/v1/instances",
    body,
    idempotencyKey
  );
  if (response.status === 202) {
    cleanupTargets.set(response.json.id, page);
  }
  return response;
}

async function terminateThroughApi(page, deploymentId) {
  const response = await api(
    page,
    "POST",
    `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`,
    { acknowledge_data_loss: true }
  );
  assert.equal(response.status, 202, JSON.stringify(response.json));
  await waitStatus(page, deploymentId, ["TERMINATED"], 180_000);
  cleanupTargets.delete(deploymentId);
}

async function terminateThroughUi(page, deploymentId, name) {
  const detailPage = await page.context().newPage();
  await stableGoto(detailPage, 
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(deploymentId)}`,
    { waitUntil: "networkidle" }
  );
  await detailPage.getByRole("button", { name: "Terminate", exact: true }).click();
  await detailPage
    .getByLabel(/I understand that all files/)
    .check();
  await detailPage.locator("#terminate-name").fill(name);
  await detailPage
    .getByRole("button", { name: "Terminate permanently", exact: true })
    .click();
  await waitStatus(page, deploymentId, ["TERMINATED"], 180_000);
  cleanupTargets.delete(deploymentId);
  await detailPage.close();
}

async function deployThroughUi(
  page,
  {
    offer,
    gpuCount,
    templateName,
    name,
    storageGb,
    env = ""
  }
) {
  await stableGoto(page, 
    `${BASE_URL}/deploy?offer=${encodeURIComponent(offer.id)}`,
    { waitUntil: "networkidle" }
  );
  await page.locator(".wizard-card").waitFor();
  await page
    .locator(".segmented button")
    .filter({ hasText: new RegExp(`^${gpuCount}$`) })
    .click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page
    .locator(".template-option")
    .filter({ hasText: templateName })
    .click();
  await page.getByRole("button", { name: "Continue" }).click();
  const resourcesReady = await waitUntil(
    "scheduler resource controls",
    async () => {
      if (await page.locator(".included-package-grid").isVisible()) {
        return true;
      }
      const retry = page.getByRole("button", { name: "Try again" });
      if (await retry.isVisible()) {
        await retry.click();
      }
      return false;
    },
    30_000,
    500
  );
  assert.equal(resourcesReady, true);
  await page
    .locator('[aria-label="Total local encrypted SSD value"]')
    .fill(String(storageGb));
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator("#instance-name").fill(name);
  const keySelect = page.locator("#instance-key");
  await keySelect.waitFor();
  await keySelect.selectOption({ index: 1 });
  if (env) await page.locator("#instance-env").fill(env);
  const started = Date.now();
  await Promise.all([
    page.waitForURL("**/dashboard/instances/**", { timeout: 30_000 }),
    page
      .getByRole("button", { name: "Deploy through scheduler" })
      .click()
  ]);
  const deploymentId = decodeURIComponent(
    new URL(page.url()).pathname.split("/").pop()
  );
  cleanupTargets.set(deploymentId, page);
  return { deploymentId, started };
}

function sshToInstance(host, port, keyPath, remoteCommand, input) {
  const result = spawnSync(
    "ssh",
    [
      "-p",
      String(port),
      "-i",
      keyPath,
      "-o",
      "IdentitiesOnly=yes",
      "-o",
      "BatchMode=yes",
      "-o",
      "StrictHostKeyChecking=no",
      "-o",
      "UserKnownHostsFile=/dev/null",
      "-o",
      "LogLevel=ERROR",
      `root@${host}`,
      remoteCommand
    ],
    {
      input,
      encoding: "utf8",
      timeout: 90_000,
      maxBuffer: 8 * 1024 * 1024
    }
  );
  assert.equal(
    result.status,
    0,
    `Instance SSH failed (${result.status}): ${result.stderr.slice(0, 500)}`
  );
  return result.stdout;
}

function instanceSshOptions(port, keyPath) {
  return [
    "-P",
    String(port),
    "-i",
    keyPath,
    "-o",
    "IdentitiesOnly=yes",
    "-o",
    "BatchMode=yes",
    "-o",
    "StrictHostKeyChecking=no",
    "-o",
    "UserKnownHostsFile=/dev/null",
    "-o",
    "LogLevel=ERROR"
  ];
}

function interactiveSsh(host, port, keyPath) {
  const result = spawnSync(
    "ssh",
    [
      "-tt",
      "-p",
      String(port),
      "-i",
      keyPath,
      "-o",
      "IdentitiesOnly=yes",
      "-o",
      "BatchMode=yes",
      "-o",
      "StrictHostKeyChecking=no",
      "-o",
      "UserKnownHostsFile=/dev/null",
      "-o",
      "LogLevel=ERROR",
      `root@${host}`
    ],
    {
      input: "printf 'PTY_SESSION_OK'; tty; exit\n",
      encoding: "utf8",
      timeout: 30_000
    }
  );
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /PTY_SESSION_OK/);
  assert.match(result.stdout, /\/dev\/pts\//);
}

function copyWithScp(host, port, keyPath, localPath, remotePath) {
  const result = spawnSync(
    "scp",
    [
      "-P",
      String(port),
      "-i",
      keyPath,
      "-o",
      "IdentitiesOnly=yes",
      "-o",
      "BatchMode=yes",
      "-o",
      "StrictHostKeyChecking=no",
      "-o",
      "UserKnownHostsFile=/dev/null",
      "-o",
      "LogLevel=ERROR",
      localPath,
      `root@${host}:${remotePath}`
    ],
    { encoding: "utf8", timeout: 30_000 }
  );
  assert.equal(result.status, 0, result.stderr);
}

function copyWithSftp(host, port, keyPath, batchPath) {
  const result = spawnSync(
    "sftp",
    [
      ...instanceSshOptions(port, keyPath),
      "-b",
      batchPath,
      `root@${host}`
    ],
    { encoding: "utf8", timeout: 30_000 }
  );
  assert.equal(result.status, 0, result.stderr);
}

function assertForwardingDenied(host, port, keyPath) {
  const result = spawnSync(
    "ssh",
    [
      "-N",
      "-p",
      String(port),
      "-i",
      keyPath,
      "-o",
      "ExitOnForwardFailure=yes",
      "-o",
      "IdentitiesOnly=yes",
      "-o",
      "BatchMode=yes",
      "-o",
      "StrictHostKeyChecking=no",
      "-o",
      "UserKnownHostsFile=/dev/null",
      "-o",
      "LogLevel=ERROR",
      "-R",
      "22990:127.0.0.1:22",
      `root@${host}`
    ],
    { encoding: "utf8", timeout: 10_000 }
  );
  assert.notEqual(result.status, 0);
  assert.match(
    `${result.stdout}${result.stderr}`,
    /remote port forwarding failed|administratively prohibited|forwarding/i
  );
}

async function waitMiningRestored(targetNames, expectedCount = 5) {
  return waitUntil(
    `mining restoration ${[...targetNames].join(",")}`,
    async () => {
      const miners = rig2Miners();
      if (
        miners.size === expectedCount &&
        [...targetNames].every((name) => miners.has(name))
      ) {
        return miners;
      }
      return null;
    },
    90_000,
    1_000
  );
}

try {
  generateKey(customerAKey);
  generateKey(customerBKey);
  const customerAPublic = fs.readFileSync(`${customerAKey}.pub`, "utf8").trim();
  const customerBPublic = fs.readFileSync(`${customerBKey}.pub`, "utf8").trim();
  const runId = Date.now().toString(36);

  progress("Capturing public pages and mobile layouts");
  const visualContext = await browser.newContext({
    viewport: { width: 1440, height: 1000 }
  });
  const visual = await visualContext.newPage();
  await stableGoto(visual, `${BASE_URL}/`, { waitUntil: "networkidle" });
  await screenshot(visual, "landing-desktop");
  for (const [route, name] of [
    ["/gpus", "gpu-marketplace"],
    ["/pricing", "pricing"],
    ["/docs", "documentation"],
    ["/about", "about"],
    ["/faq", "faq"],
    ["/status", "service-status"],
    ["/privacy", "privacy-placeholder"],
    ["/terms", "terms-placeholder"],
    ["/login", "login"]
  ]) {
    await stableGoto(visual, `${BASE_URL}${route}`, { waitUntil: "networkidle" });
    await screenshot(visual, name, route !== "/login");
  }
  const mobileContext = await browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true
  });
  const mobile = await mobileContext.newPage();
  await stableGoto(mobile, `${BASE_URL}/`, { waitUntil: "networkidle" });
  await screenshot(mobile, "landing-mobile");
  await stableGoto(mobile, `${BASE_URL}/gpus`, { waitUntil: "networkidle" });
  await screenshot(mobile, "gpu-marketplace-mobile");
  await mobileContext.close();

  progress("Signing in owner, customer A, and customer B");
  const owner = await login(
    OWNER_EMAIL,
    process.env.CORESOME_E2E_OWNER_PASSWORD
  );
  const customerA = await login(
    CUSTOMER_A_EMAIL,
    process.env.CORESOME_E2E_CUSTOMER_A_PASSWORD
  );
  const customerB = await login(
    CUSTOMER_B_EMAIL,
    process.env.CORESOME_E2E_CUSTOMER_B_PASSWORD
  );

  await stableGoto(owner.page, `${BASE_URL}/admin`, { waitUntil: "networkidle" });
  await owner.page.getByText("Fleet & health", { exact: true }).waitFor();
  await owner.page.getByRole("heading", {
    name: "Standard package capacity audit"
  }).waitFor();
  await screenshot(owner.page, "admin-overview");
  const ownerMobile = await login(
    OWNER_EMAIL,
    process.env.CORESOME_E2E_OWNER_PASSWORD,
    { width: 390, height: 844 }
  );
  await stableGoto(ownerMobile.page, `${BASE_URL}/admin`, {
    waitUntil: "networkidle"
  });
  await ownerMobile.page.getByRole("heading", {
    name: "Standard package capacity audit"
  }).waitFor();
  const adminMobileWidth = await ownerMobile.page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth
  }));
  assert.ok(
    adminMobileWidth.document <= adminMobileWidth.viewport + 1,
    `admin page overflowed mobile viewport: ${JSON.stringify(adminMobileWidth)}`
  );
  await screenshot(
    ownerMobile.page,
    "admin-capacity-audit-mobile",
    true
  );
  await ownerMobile.context.close();
  await stableGoto(customerA.page, `${BASE_URL}/dashboard`, {
    waitUntil: "networkidle"
  });
  await screenshot(customerA.page, "customer-dashboard-empty");

  progress("Adding SSH keys and simulated test credit through the UI");
  await addSshKey(
    customerA.page,
    `Phase 2B Laptop A ${runId}`,
    customerAPublic
  );
  await addSshKey(
    customerB.page,
    `Phase 2B Laptop B ${runId}`,
    customerBPublic
  );
  await topUp(customerA.page);
  await screenshot(customerA.page, "billing-simulated");

  const offersResponse = await api(
    customerA.page,
    "GET",
    "/api/v1/public/offers"
  );
  assert.equal(offersResponse.status, 200);
  const rig2Offer = offersResponse.json.offers.find((offer) =>
    offer.model.includes("RTX 4090")
  );
  assert.ok(rig2Offer, "Rig 2 RTX 4090 offer was not advertised");
  assert.equal(rig2Offer.available_count, 4);

  progress("Testing invalid requests, unavailable template, and zero-balance denial");
  const zeroBalanceAccount = await (async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    await stableGoto(page, `${BASE_URL}/login`, { waitUntil: "networkidle" });
    await page.locator("#auth-email").fill(ZERO_BALANCE_EMAIL);
    await page
      .locator("#auth-password")
      .fill(process.env.CORESOME_E2E_ZERO_PASSWORD);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL("**/dashboard");
    return { context, page };
  })();
  await addSshKey(
    zeroBalanceAccount.page,
    `Phase 2B Zero Balance ${runId}`,
    customerAPublic
  );
  const baseBody = {
    name: `invalid-${runId}`,
    offer_id: rig2Offer.id,
    template_id: "pytorch-cuda",
    gpu_count: 1,
    storage_gb: 20,
    ssh_key_id: (
      await api(zeroBalanceAccount.page, "GET", "/api/v1/account/ssh-keys")
    ).json.ssh_keys[0].id
  };
  const invalidStorage = await directDeploy(zeroBalanceAccount.page, {
    ...baseBody,
    gpu_count: 2,
    storage_gb: 20,
    expected_pricing_version: 1,
    expected_policy_version: 1,
    expected_hourly_usd: 0
  });
  assert.equal(invalidStorage.status, 400);
  assert.equal(invalidStorage.json.error, "INVALID_STORAGE");
  const unavailableTemplate = await directDeploy(zeroBalanceAccount.page, {
    ...baseBody,
    template_id: "comfyui",
    expected_pricing_version: 1,
    expected_policy_version: 1,
    expected_hourly_usd: 0
  });
  assert.equal(unavailableTemplate.status, 409);
  assert.equal(unavailableTemplate.json.error, "TEMPLATE_UNAVAILABLE");
  const excessiveQuote = await pricingQuote(zeroBalanceAccount.page, {
    offerId: rig2Offer.id,
    templateId: "pytorch-cuda",
    gpuCount: 1,
    storageGb: 8000
  });
  const excessiveResources = await directDeploy(zeroBalanceAccount.page, withQuote({
    ...baseBody,
    storage_gb: 8000
  }, excessiveQuote));
  assert.equal(excessiveResources.status, 409);
  assert.equal(excessiveResources.json.error, "RESOURCE_LIMIT_CHANGED");
  const insufficientQuote = await pricingQuote(zeroBalanceAccount.page, {
    offerId: rig2Offer.id,
    templateId: "pytorch-cuda",
    gpuCount: 1,
    storageGb: 20
  });
  const insufficientBalance = await directDeploy(
    zeroBalanceAccount.page,
    withQuote(baseBody, insufficientQuote)
  );
  assert.equal(insufficientBalance.status, 402);
  assert.equal(
    insufficientBalance.json.error,
    "INSUFFICIENT_TEST_BALANCE"
  );
  await zeroBalanceAccount.context.close();
  await topUp(customerB.page);
  progress("Live negative request checks passed");

  progress("Scenario C: simultaneous over-capacity requests from two customers");
  const concurrentKeyA = crypto.randomUUID();
  const concurrentKeyB = crypto.randomUUID();
  const common = {
    offer_id: rig2Offer.id,
    template_id: "pytorch-cuda",
    ssh_key_id: (await api(customerA.page, "GET", "/api/v1/account/ssh-keys"))
      .json.ssh_keys[0].id
  };
  const customerBKeyId = (
    await api(customerB.page, "GET", "/api/v1/account/ssh-keys")
  ).json.ssh_keys[0].id;
  const concurrentQuoteA = await pricingQuote(customerA.page, {
    offerId: rig2Offer.id,
    templateId: "pytorch-cuda",
    gpuCount: 3,
    storageGb: 60
  });
  const concurrentQuoteB = await pricingQuote(customerB.page, {
    offerId: rig2Offer.id,
    templateId: "pytorch-cuda",
    gpuCount: 2,
    storageGb: 40
  });
  const [concurrentA, concurrentB] = await Promise.all([
    api(
      customerA.page,
      "POST",
      "/api/v1/instances",
      withQuote({
        ...common,
        name: `scenario-c-a-${runId}`,
        gpu_count: 3,
        storage_gb: 60
      }, concurrentQuoteA),
      concurrentKeyA
    ),
    api(
      customerB.page,
      "POST",
      "/api/v1/instances",
      withQuote({
        ...common,
        ssh_key_id: customerBKeyId,
        name: `scenario-c-b-${runId}`,
        gpu_count: 2,
        storage_gb: 40
      }, concurrentQuoteB),
      concurrentKeyB
    )
  ]);
  const statuses = [concurrentA.status, concurrentB.status].sort();
  assert.deepEqual(statuses, [202, 409]);
  const winner =
    concurrentA.status === 202
      ? { page: customerA.page, response: concurrentA }
      : { page: customerB.page, response: concurrentB };
  const loser =
    concurrentA.status === 202
      ? { page: customerB.page }
      : { page: customerA.page };
  const winnerId = winner.response.json.id;
  cleanupTargets.set(winnerId, winner.page);
  for (const [suffix, method, body] of [
    ["", "GET", undefined],
    ["/metrics", "GET", undefined],
    ["/logs?tail=20", "GET", undefined],
    ["/stop", "POST", {}]
  ]) {
    const denied = await api(
      loser.page,
      method,
      `/api/v1/instances/${encodeURIComponent(winnerId)}${suffix}`,
      body
    );
    assert.equal(denied.status, 404, `${method} ${suffix} leaked cross-account data`);
  }
  await stableGoto(loser.page, 
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(winnerId)}`,
    { waitUntil: "networkidle" }
  );
  await loser.page.getByText("Instance unavailable").waitFor();
  await screenshot(loser.page, "cross-account-denied", false);
  await waitStatus(winner.page, winnerId, ["READY"], 180_000);
  await stableGoto(winner.page, 
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(winnerId)}`,
    { waitUntil: "networkidle" }
  );
  await screenshot(winner.page, "scenario-c-concurrent-winner");
  await terminateThroughApi(winner.page, winnerId);
  await waitMiningRestored(
    new Set([
      "coresome-pearl-06177836",
      "coresome-pearl-1ec8e934",
      "coresome-pearl-26bda789",
      "coresome-pearl-4d894d9b",
      "coresome-pearl-95d7455c"
    ])
  );
  report.scenarios.concurrent_capacity = {
    statuses,
    cross_account_status: 404,
    scheduler_conflict: true
  };
  progress("Scenario C passed");

  progress("Scenario E: duplicate submission returns one deployment");
  const duplicateQuote = await pricingQuote(customerA.page, {
    offerId: rig2Offer.id,
    templateId: "pytorch-cuda",
    gpuCount: 1,
    storageGb: 20
  });
  const duplicateBody = withQuote({
    name: `scenario-e-duplicate-${runId}`,
    offer_id: rig2Offer.id,
    template_id: "pytorch-cuda",
    gpu_count: 1,
    storage_gb: 20,
    ssh_key_id: common.ssh_key_id
  }, duplicateQuote);
  const duplicateKey = crypto.randomUUID();
  const [duplicateOne, duplicateTwo] = await Promise.all([
    api(
      customerA.page,
      "POST",
      "/api/v1/instances",
      duplicateBody,
      duplicateKey
    ),
    api(
      customerA.page,
      "POST",
      "/api/v1/instances",
      duplicateBody,
      duplicateKey
    )
  ]);
  assert.equal(duplicateOne.status, 202);
  assert.equal(duplicateTwo.status, 202);
  assert.equal(duplicateOne.json.id, duplicateTwo.json.id);
  cleanupTargets.set(duplicateOne.json.id, customerA.page);
  await waitStatus(customerA.page, duplicateOne.json.id, ["READY"], 180_000);
  await terminateThroughApi(customerA.page, duplicateOne.json.id);
  await waitMiningRestored(
    new Set([
      "coresome-pearl-06177836",
      "coresome-pearl-1ec8e934",
      "coresome-pearl-26bda789",
      "coresome-pearl-4d894d9b",
      "coresome-pearl-95d7455c"
    ])
  );
  report.scenarios.duplicate_submission = {
    same_deployment: true,
    statuses: [duplicateOne.status, duplicateTwo.status]
  };
  progress("Duplicate submission passed");

  progress("Scenario A + D: deploy one GPU through the browser, validate CUDA and storage");
  const minersBeforeA = rig2Miners();
  const scenarioAName = `scenario-a-${runId}`;
  const expectedQuoteA = await pricingQuote(customerA.page, {
    offerId: rig2Offer.id,
    templateId: "pytorch-cuda",
    gpuCount: 1,
    storageGb: 20
  });
  const scenarioA = await deployThroughUi(customerA.page, {
    offer: rig2Offer,
    gpuCount: 1,
    templateName: "PyTorch + CUDA",
    name: scenarioAName,
    storageGb: 20,
    env: "PHASE2B_TEST=scenario-a"
  });
  await screenshot(customerA.page, "scenario-a-provisioning");
  const readyA = await waitStatus(
    customerA.page,
    scenarioA.deploymentId,
    ["READY"],
    240_000
  );
  assert.equal(readyA.pricing.quote_id, expectedQuoteA.quote_id);
  assert.equal(
    readyA.hourly_estimate_usd,
    expectedQuoteA.totals.per_hour_usd
  );
  assert.equal(readyA.pricing.configuration.vcpus, 8);
  assert.equal(readyA.pricing.configuration.memory_mb, 24576);
  assert.equal(readyA.pricing.configuration.included_storage_gib, 20);
  assert.equal(readyA.pricing.configuration.additional_storage_gib, 0);
  report.scenarios.scenario_a = {
    provisioning_seconds: (Date.now() - scenarioA.started) / 1000
  };
  const mappingA = controlLookupByName(scenarioAName);
  assert.equal(mappingA.host_id, "rig2");
  assert.equal(mappingA.gpu_uuids.length, 1);
  assert.notEqual(mappingA.gpu_uuids[0], QUARANTINED_RIG2_UUID);
  const minersDuringA = rig2Miners();
  assertMinerIsolation(minersBeforeA, minersDuringA, mappingA.gpu_uuids);
  assert.equal(minersDuringA.size, 4);
  await screenshot(customerA.page, "scenario-a-ready");

  const sshA = readyA.ssh;
  assert.ok(sshA);
  interactiveSsh(sshA.host, sshA.port, customerAKey);
  const torchA = sshToInstance(
    sshA.host,
    sshA.port,
    customerAKey,
    "python3 -",
    `
import os
import torch
print("devices=" + str(torch.cuda.device_count()))
print("phase2b_env=" + os.environ.get("PHASE2B_TEST", ""))
for line in open("/proc/self/status"):
    if line.startswith("CapEff:"):
        print("capeff=" + line.split()[1])
x = torch.randn(1024, 1024, device="cuda")
y = x @ x
torch.cuda.synchronize()
print("matmul_ok=" + str(float(y.sum().item())))
`
  );
  assert.match(torchA, /devices=1/);
  assert.match(torchA, /phase2b_env=scenario-a/);
  const capEffMatch = torchA.match(/capeff=([0-9a-f]+)/i);
  assert.ok(capEffMatch);
  assert.equal(
    (BigInt(`0x${capEffMatch[1]}`) & (1n << 29n)) === 0n,
    true,
    "customer session must not retain CAP_AUDIT_WRITE"
  );
  assert.match(torchA, /matmul_ok=/);

  const scpSource = path.join(temporary, "phase2b-scp.txt");
  const sftpSource = path.join(temporary, "phase2b-sftp.txt");
  const sftpBatch = path.join(temporary, "phase2b-sftp.batch");
  fs.writeFileSync(scpSource, "scp-upload-ok\n");
  fs.writeFileSync(sftpSource, "sftp-upload-ok\n");
  copyWithScp(
    sshA.host,
    sshA.port,
    customerAKey,
    scpSource,
    "/workspace/phase2b-scp.txt"
  );
  assert.equal(
    sshToInstance(
      sshA.host,
      sshA.port,
      customerAKey,
      "cat /workspace/phase2b-scp.txt"
    ).trim(),
    "scp-upload-ok"
  );
  fs.writeFileSync(
    sftpBatch,
    `put ${sftpSource} /workspace/phase2b-sftp.txt\n`
  );
  copyWithSftp(sshA.host, sshA.port, customerAKey, sftpBatch);
  assert.equal(
    sshToInstance(
      sshA.host,
      sshA.port,
      customerAKey,
      "cat /workspace/phase2b-sftp.txt"
    ).trim(),
    "sftp-upload-ok"
  );
  assertForwardingDenied(sshA.host, sshA.port, customerAKey);

  const persistenceToken = crypto.randomBytes(24).toString("hex");
  sshToInstance(
    sshA.host,
    sshA.port,
    customerAKey,
    `printf '%s' '${persistenceToken}' > /workspace/phase2b-persist.txt && sync`
  );
  const loadCode =
    'import torch,time; x=torch.randn(8192,8192,device="cuda"); end=time.time()+50\nwhile time.time()<end: y=x@x; torch.cuda.synchronize()';
  sshToInstance(
    sshA.host,
    sshA.port,
    customerAKey,
    `nohup python3 -c '${loadCode}' >/tmp/phase2b-load.log 2>&1 </dev/null & echo LOAD_STARTED`
  );
  const liveMetrics = await waitUntil(
    "live GPU utilization",
    async () => {
      const response = await api(
        customerA.page,
        "GET",
        `/api/v1/instances/${encodeURIComponent(scenarioA.deploymentId)}/metrics`
      );
      const util = response.json?.gpu?.[0]?.utilization_percent;
      return response.status === 200 && typeof util === "number" && util > 1
        ? response.json
        : null;
    },
    60_000,
    2_000
  );
  assert.ok(liveMetrics.gpu[0].temperature_c > 0);
  await stableGoto(customerA.page, 
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(scenarioA.deploymentId)}`,
    { waitUntil: "networkidle" }
  );
  await customerA.page.getByRole("tab", { name: "Monitoring" }).click();
  await customerA.page.getByText("CPU utilization").waitFor();
  await screenshot(customerA.page, "scenario-a-monitoring");

  const usageBeforeStop = await api(
    customerA.page,
    "GET",
    "/api/v1/billing/summary"
  );
  assert.equal(usageBeforeStop.status, 200);
  assert.ok(usageBeforeStop.json.open_usage_usd > 0);
  assert.ok(
    usageBeforeStop.json.usage.some(
      (item) => item.deployment_id === scenarioA.deploymentId && item.open
    )
  );
  await stableGoto(customerA.page, `${BASE_URL}/dashboard/billing`, {
    waitUntil: "networkidle"
  });
  await screenshot(customerA.page, "billing-usage");

  await stableGoto(customerA.page, 
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(scenarioA.deploymentId)}`,
    { waitUntil: "networkidle" }
  );
  await customerA.page
    .getByRole("button", { name: "Stop", exact: true })
    .click();
  await waitStatus(customerA.page, scenarioA.deploymentId, ["STOPPED"], 180_000);
  await customerA.page.reload({ waitUntil: "networkidle" });
  await customerA.page
    .getByRole("button", { name: "Start", exact: true })
    .click();
  await waitStatus(customerA.page, scenarioA.deploymentId, ["READY"], 180_000);
  const persistedAfterStart = sshToInstance(
    sshA.host,
    sshA.port,
    customerAKey,
    "cat /workspace/phase2b-persist.txt"
  ).trim();
  assert.equal(persistedAfterStart, persistenceToken);

  await customerA.page.reload({ waitUntil: "networkidle" });
  await customerA.page
    .getByRole("button", { name: "Restart", exact: true })
    .click();
  let observedRestartTransition = false;
  await waitUntil(
    "restart transition",
    async () => {
      const current = await instance(
        customerA.page,
        scenarioA.deploymentId
      );
      if (
        current.status === 200 &&
        ["STOPPING", "STOPPED", "STARTING"].includes(current.json.status)
      ) {
        observedRestartTransition = true;
      }
      return observedRestartTransition && current.json?.status === "READY"
        ? current.json
        : null;
    },
    180_000,
    1_000
  );
  const persistedAfterRestart = sshToInstance(
    sshA.host,
    sshA.port,
    customerAKey,
    "cat /workspace/phase2b-persist.txt"
  ).trim();
  assert.equal(persistedAfterRestart, persistenceToken);

  await terminateThroughUi(
    customerA.page,
    scenarioA.deploymentId,
    scenarioAName
  );
  const minersRestoredA = await waitMiningRestored(
    new Set(minersBeforeA.keys()),
    5
  );
  for (const [name, id] of minersBeforeA) {
    if (!mappingA.gpu_uuids.map(targetMinerName).includes(name)) {
      assert.equal(minersRestoredA.get(name), id);
    }
  }
  const billingAfterA = await api(
    customerA.page,
    "GET",
    "/api/v1/billing/summary"
  );
  assert.ok(
    billingAfterA.json.transactions.some(
      (entry) => entry.kind === "USAGE" && entry.amount_usd < 0
    )
  );
  report.scenarios.scenario_a = {
    ...report.scenarios.scenario_a,
    torch_passed: true,
    telemetry_gpu_utilization: liveMetrics.gpu[0].utilization_percent,
    telemetry_temperature_c: liveMetrics.gpu[0].temperature_c,
    storage_preserved_stop_start: true,
    storage_preserved_restart: true,
    usage_metered: true,
    simulated_charge_finalized: true,
    mining_restored: true,
    unrelated_miners_unchanged: true
  };
  progress("Scenario A + D passed");

  progress("Scenario B: real four-GPU deployment while quarantined GPU 81 keeps mining");
  const minersBeforeB = rig2Miners();
  assert.equal(minersBeforeB.size, 5);
  const scenarioBName = `scenario-b-${runId}`;
  const expectedQuoteB = await pricingQuote(customerA.page, {
    offerId: rig2Offer.id,
    templateId: "pytorch-cuda",
    gpuCount: 4,
    storageGb: 120
  });
  const scenarioB = await deployThroughUi(customerA.page, {
    offer: rig2Offer,
    gpuCount: 4,
    templateName: "PyTorch + CUDA",
    name: scenarioBName,
    storageGb: 120,
    env: "PHASE2B_TEST=scenario-b"
  });
  const readyB = await waitStatus(
    customerA.page,
    scenarioB.deploymentId,
    ["READY"],
    240_000
  );
  assert.equal(readyB.pricing.quote_id, expectedQuoteB.quote_id);
  assert.equal(
    readyB.hourly_estimate_usd,
    expectedQuoteB.totals.per_hour_usd
  );
  assert.equal(readyB.pricing.configuration.vcpus, 32);
  assert.equal(readyB.pricing.configuration.memory_gib, 96);
  assert.equal(readyB.pricing.configuration.included_storage_gib, 80);
  assert.equal(readyB.pricing.configuration.additional_storage_gib, 40);
  const mappingB = controlLookupByName(scenarioBName);
  assert.equal(mappingB.host_id, "rig2");
  assert.equal(mappingB.gpu_uuids.length, 4);
  assert.equal(new Set(mappingB.gpu_uuids).size, 4);
  assert.equal(mappingB.gpu_uuids.includes(QUARANTINED_RIG2_UUID), false);
  const minersDuringB = rig2Miners();
  assert.equal(minersDuringB.size, 1);
  assert.equal(
    minersDuringB.get("coresome-pearl-4d894d9b"),
    minersBeforeB.get("coresome-pearl-4d894d9b")
  );
  await stableGoto(customerA.page, 
    `${BASE_URL}/dashboard/instances/${encodeURIComponent(scenarioB.deploymentId)}`,
    { waitUntil: "networkidle" }
  );
  await customerA.page.getByText("96.0 GB aggregate VRAM").waitFor();
  await screenshot(customerA.page, "scenario-b-four-gpu");

  const sshB = readyB.ssh;
  assert.ok(sshB);
  interactiveSsh(sshB.host, sshB.port, customerAKey);
  const visibleUuids = sshToInstance(
    sshB.host,
    sshB.port,
    customerAKey,
    "nvidia-smi --query-gpu=uuid --format=csv,noheader"
  )
    .trim()
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .sort();
  assert.deepEqual(visibleUuids, [...mappingB.gpu_uuids].sort());
  const multiGpu = sshToInstance(
    sshB.host,
    sshB.port,
    customerAKey,
    "python3 -",
    `
import os
import torch
count=torch.cuda.device_count()
print("devices="+str(count))
print("phase2b_env="+os.environ.get("PHASE2B_TEST", ""))
for index in range(count):
    x=torch.randn(1024,1024,device="cuda:"+str(index))
    y=x@x
    torch.cuda.synchronize()
    print("device_ok_"+str(index))
`
  );
  assert.match(multiGpu, /devices=4/);
  assert.match(multiGpu, /phase2b_env=scenario-b/);
  for (let index = 0; index < 4; index += 1) {
    assert.match(multiGpu, new RegExp(`device_ok_${index}`));
  }
  await terminateThroughUi(
    customerA.page,
    scenarioB.deploymentId,
    scenarioBName
  );
  const minersRestoredB = await waitMiningRestored(
    new Set(minersBeforeB.keys()),
    5
  );
  assert.equal(
    minersRestoredB.get("coresome-pearl-4d894d9b"),
    minersBeforeB.get("coresome-pearl-4d894d9b")
  );
  report.scenarios.scenario_b = {
    provisioning_seconds: (Date.now() - scenarioB.started) / 1000,
    gpu_count: 4,
    exact_gpu_uuids_verified: true,
    multi_gpu_torch_passed: true,
    aggregate_vram_displayed: true,
    quarantined_gpu81_container_id_preserved: true,
    mining_restored: true
  };
  progress("Scenario B passed");

  progress("Verifying clean final infrastructure state");
  const finalControl = controlSummary();
  const allowedExistingInstances = Number(
    process.env.CORESOME_E2E_EXISTING_INSTANCES ?? "0"
  );
  const allowedExistingClaims = Number(
    process.env.CORESOME_E2E_EXISTING_CLAIMS ?? "0"
  );
  assert.equal(
    finalControl.summary.instances_active,
    allowedExistingInstances
  );
  assert.equal(finalControl.gpu_claims, allowedExistingClaims);
  assert.equal(
    finalControl.summary.gpus_rented,
    allowedExistingClaims
  );
  assert.equal(
    finalControl.summary.gpus_mining,
    20 - allowedExistingClaims
  );
  assert.ok(
    finalControl.hosts.every((host) => host.agent_version === "0.2.7")
  );
  report.cleanup = finalControl;
  report.finished_at = new Date().toISOString();
  report.success = true;
  fs.writeFileSync(
    path.join(SCREENSHOT_DIR, "live-validation-results.json"),
    JSON.stringify(report, null, 2) + "\n"
  );
  progress("All live browser scenarios passed");
} catch (error) {
  report.finished_at = new Date().toISOString();
  report.error = String(error?.stack ?? error);
  fs.writeFileSync(
    path.join(SCREENSHOT_DIR, "live-validation-results.json"),
    JSON.stringify(report, null, 2) + "\n"
  );
  throw error;
} finally {
  for (const [deploymentId, page] of cleanupTargets) {
    try {
      await api(
        page,
        "POST",
        `/api/v1/instances/${encodeURIComponent(deploymentId)}/terminate`,
        { acknowledge_data_loss: true }
      );
    } catch {
      // Preserve the original failure. Cleanup is also visible in control state.
    }
  }
  await browser.close();
  fs.rmSync(temporary, { recursive: true, force: true });
}
