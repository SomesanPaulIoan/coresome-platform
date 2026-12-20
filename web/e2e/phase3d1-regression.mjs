import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const PUBLIC_URL = (process.env.CORESOME_PHASE3D1_PUBLIC_URL ?? "https://coresome.eu").replace(/\/$/, "");
const PRIVATE_ADMIN_URL = (process.env.CORESOME_PHASE3D1_ADMIN_URL ?? "http://100.119.169.43:8443").replace(/\/$/, "");
const adminPath = process.env.CORESOME_PHASE3D1_ADMIN_ACCOUNT ?? "/tmp/coresome-phase3a-accounts-5ed72a7/admin.account.json";
const customerPath = process.env.CORESOME_PHASE3D1_CUSTOMER_ACCOUNT ?? "/tmp/phase3c-browser-account-a.json";
const screenshotDir = process.env.CORESOME_PHASE3D1_SCREENSHOT_DIR ?? path.join(repoRoot, "screenshots/phase3d1/after");
const outputPath = process.env.CORESOME_PHASE3D1_OUTPUT ?? path.join(repoRoot, "docs/evidence/phase3d1-production-regression.json");
const admin = JSON.parse(fs.readFileSync(adminPath, "utf8"));
const customer = JSON.parse(fs.readFileSync(customerPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const result = {
  phase: "3D.1-production-regression",
  started_at: Math.floor(Date.now() / 1000),
  completed_at: null,
  passed: false,
  credentials_recorded: false,
  screenshots: [],
  pages: [],
  failures: [],
};

function attach(page, events) {
  page.on("console", (message) => {
    if (message.type() === "error") {
      events.push({ kind: "console", text: message.text().slice(0, 400) });
    }
  });
  page.on("pageerror", (error) => {
    events.push({ kind: "pageerror", text: String(error).slice(0, 400) });
  });
  page.on("requestfailed", (request) => {
    events.push({ kind: "requestfailed", url: request.url().slice(0, 400), reason: request.failure()?.errorText ?? "failed" });
  });
  page.on("response", (response) => {
    if (response.status() >= 400) {
      events.push({ kind: "http", status: response.status(), url: response.url().slice(0, 400) });
    }
  });
}

async function capture(page, name, { fullPage = false } = {}) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(120);
  const destination = path.join(screenshotDir, `${name}.png`);
  await page.screenshot({ path: destination, fullPage, animations: "disabled", timeout: 20_000 });
  result.screenshots.push(path.basename(destination));
  return path.basename(destination);
}

async function login(page, base, entry) {
  await page.goto(`${base}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(entry.email);
  await page.locator('input[type="password"]').fill(entry.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(100);
  }
}

async function audit(context, name, url, readySelector, { screenshot, fullPage = false, checks = [] } = {}) {
  const page = await context.newPage();
  const events = [];
  attach(page, events);
  const record = { name, url: url.replace(PUBLIC_URL, "<public>").replace(PRIVATE_ADMIN_URL, "<private-admin>"), events, checks: {}, screenshot: null };
  try {
    const response = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 30_000 });
    record.http_status = response?.status() ?? 0;
    await page.locator(readySelector).first().waitFor({ timeout: 40_000 });
    if (url.includes("/deploy?offer=")) {
      await page.waitForFunction(
        () => {
          const text = document.body.innerText;
          return /GPU quantity/i.test(text) && !/Updating price/i.test(text);
        },
        null,
        { timeout: 40_000 },
      );
    }
    await page.waitForTimeout(700);
    const body = await page.locator("body").innerText();
    record.generic_error_visible = /Something went wrong|The request could not be completed/i.test(body);
    const failedChecks = [];
    for (const [label, fn] of checks) {
      record.checks[label] = Boolean(await fn(body, page));
      if (!record.checks[label]) failedChecks.push(label);
    }
    if (failedChecks.length) {
      record.error = `checks failed: ${failedChecks.join(", ")}`;
      result.failures.push(`${name}: ${record.error}`);
    }
    if (screenshot) {
      await setTheme(page, "light");
      record.screenshot = await capture(page, screenshot, { fullPage });
    }
  } catch (error) {
    record.error = String(error).slice(0, 1000);
    result.failures.push(`${name}: ${record.error}`);
    try {
      if (screenshot) record.screenshot = await capture(page, `${screenshot}-failed`, { fullPage });
    } catch {}
  } finally {
    await page.close();
  }
  if (record.http_status >= 400 || record.generic_error_visible || record.error || events.length) {
    if (!record.error) result.failures.push(`${name}: status=${record.http_status} events=${JSON.stringify(events.slice(0, 4))} generic_error=${record.generic_error_visible}`);
  }
  result.pages.push(record);
  return record;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  // Public visitor: every public route, real catalog data, filters and
  // multi-GPU configure links.
  const publicContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await audit(publicContext, "public-homepage", `${PUBLIC_URL}/`, ".home-app-card");
  const publicGpus = await audit(
    publicContext,
    "public-gpu-cloud",
    `${PUBLIC_URL}/gpus`,
    ".offer-line",
    {
      screenshot: "gpu-cloud-after-light-1440",
      checks: [
        ["fleet_20_available", (body) => /20\s+available/.test(body) && /20\s+commercially qualified/.test(body)],
        ["four_offers_visible", (_, page) => page.locator(".offer-line:not(.columns)").count().then((count) => count === 4)],
        ["rtx_4080_series_visible", (body) => /RTX 4080 Series/.test(body) && /4 available/.test(body)],
        ["retired_rows_absent", (body) => !/Mixed NVIDIA GPUs/.test(body)],
        ["environment_catalog_loaded", (_, page) => page.getByLabel("Environment", { exact: true }).locator('option[value="ubuntu-cuda"]').count().then((count) => count === 1)],
      ],
    },
  );
  const publicGpuPage = await publicContext.newPage();
  const publicGpuEvents = [];
  attach(publicGpuPage, publicGpuEvents);
  await publicGpuPage.goto(`${PUBLIC_URL}/gpus`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await publicGpuPage.locator(".offer-line:not(.columns)").first().waitFor({ timeout: 30_000 });
  await publicGpuPage.getByLabel("GPU model", { exact: true }).selectOption("RTX 4080 Series");
  await publicGpuPage.waitForTimeout(250);
  assert.equal(await publicGpuPage.locator(".offer-line:not(.columns)").count(), 1);
  const seriesRowText = await publicGpuPage.locator(".offer-line:not(.columns)").innerText();
  assert.match(seriesRowText, /4 available/);
  assert.match(seriesRowText, /From \$0\.18/);
  await publicGpuPage.getByRole("button", { name: "Reset filters" }).click();
  await publicGpuPage.getByLabel("GPU model", { exact: true }).selectOption("NVIDIA GeForce RTX 4090");
  await publicGpuPage.waitForTimeout(250);
  assert.equal(await publicGpuPage.locator(".offer-line:not(.columns)").count(), 1);
  await publicGpuPage.getByRole("button", { name: "Reset filters" }).click();
  await publicGpuPage.getByLabel("GPUs per host", { exact: true }).selectOption("6");
  await publicGpuPage.waitForTimeout(250);
  const rig3Row = publicGpuPage.locator(".offer-line:not(.columns)").filter({ hasText: "RTX 5080" }).filter({ hasText: "Bistrița" });
  await rig3Row.getByRole("link", { name: /Configure/ }).waitFor({ timeout: 20_000 });
  publicGpus.checks.multi_gpu_configure_enabled = true;
  await publicGpuPage.getByLabel("GPU model", { exact: true }).selectOption("NVIDIA GeForce RTX 4090");
  await publicGpuPage.getByLabel("Location", { exact: true }).selectOption("Bistrița, Romania");
  await publicGpuPage.getByLabel("GPUs per host", { exact: true }).selectOption("1");
  await publicGpuPage.waitForTimeout(250);
  assert.equal(await publicGpuPage.locator(".offer-line:not(.columns)").count(), 1);
  await publicGpuPage.getByRole("button", { name: "Reset filters" }).click();
  await setTheme(publicGpuPage, "dark");
  await capture(publicGpuPage, "gpu-cloud-after-dark-1440", { fullPage: true });
  await publicGpuPage.setViewportSize({ width: 390, height: 844 });
  await setTheme(publicGpuPage, "light");
  await capture(publicGpuPage, "gpu-cloud-after-light-390", { fullPage: true });
  await publicGpuPage.close();
  if (publicGpuEvents.length) result.failures.push(`public-gpu-cloud interactive: ${JSON.stringify(publicGpuEvents.slice(0, 4))}`);
  await audit(publicContext, "public-apps", `${PUBLIC_URL}/apps`, ".app-card");
  await audit(publicContext, "public-pricing", `${PUBLIC_URL}/pricing`, ".rates-list");
  await audit(publicContext, "public-documentation", `${PUBLIC_URL}/docs`, ".docs-content");
  await audit(publicContext, "public-status", `${PUBLIC_URL}/status`, ".status-grid");
  await audit(publicContext, "public-about", `${PUBLIC_URL}/about`, "h1");
  await audit(publicContext, "public-faq", `${PUBLIC_URL}/faq`, "h1");
  await audit(publicContext, "public-contact", `${PUBLIC_URL}/contact`, "h1");
  await audit(publicContext, "public-privacy", `${PUBLIC_URL}/privacy`, "h1");
  await audit(publicContext, "public-terms", `${PUBLIC_URL}/terms`, "h1");
  await publicContext.close();

  // Approved customer: every authenticated page and both deployment flows.
  const offers = (await (await fetch(`${PUBLIC_URL}/api/v1/public/offers`)).json()).offers;
  const rig3Offer = offers.find((offer) => offer.model === "NVIDIA GeForce RTX 5080" && offer.location === "Bistrița, Romania");
  assert.ok(rig3Offer, "Rig 3 RTX 5080 offer missing");
  const customerContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const customerLoginPage = await customerContext.newPage();
  await login(customerLoginPage, PUBLIC_URL, customer);
  await customerLoginPage.close();
  await audit(customerContext, "customer-overview", `${PUBLIC_URL}/dashboard`, ".overview-page");
  await audit(customerContext, "customer-instances", `${PUBLIC_URL}/dashboard/instances`, ".instances-page");
  await audit(customerContext, "customer-apps", `${PUBLIC_URL}/apps`, ".app-card");
  await audit(customerContext, "customer-model-catalog", `${PUBLIC_URL}/apps/deploy?app=vllm-cuda`, ".app-model-options");
  await audit(customerContext, "customer-gpu-cloud", `${PUBLIC_URL}/gpus`, ".offer-line");
  await audit(customerContext, "customer-deployment-wizard", `${PUBLIC_URL}/deploy?offer=${encodeURIComponent(rig3Offer.id)}&count=6&template=ubuntu-cuda`, ".deploy-page", { checks: [["six_gpu_selection_visible", (body) => /6/.test(body) && /RTX 5080/i.test(body)]] });
  await audit(customerContext, "customer-billing", `${PUBLIC_URL}/dashboard/billing`, ".billing-page");
  await audit(customerContext, "customer-ssh-keys", `${PUBLIC_URL}/dashboard/ssh-keys`, ".keys-list");
  await audit(customerContext, "customer-security", `${PUBLIC_URL}/dashboard/security`, ".security-page");
  await audit(customerContext, "customer-support", `${PUBLIC_URL}/dashboard/support`, ".support-page");
  await audit(customerContext, "customer-documentation", `${PUBLIC_URL}/docs`, ".docs-content");

  // Model-first recommendation page must render real qualified multi-GPU
  // options after a public templates request without an offer query.
  const modelPage = await customerContext.newPage();
  const modelEvents = [];
  attach(modelPage, modelEvents);
  await modelPage.goto(`${PUBLIC_URL}/apps/deploy?app=vllm-cuda`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await modelPage.locator(".app-model-options").waitFor({ timeout: 30_000 });
  await modelPage.getByRole("button", { name: /Qwen3 14B AWQ/i }).first().click();
  await modelPage.getByRole("button", { name: /^Continue/ }).click();
  await modelPage.getByRole("heading", { name: "Workload profile" }).waitFor({ timeout: 20_000 });
  await modelPage.getByRole("button", { name: /^Continue/ }).click();
  await modelPage.getByRole("heading", { name: "Recommended GPU configuration" }).waitFor({ timeout: 30_000 });
  const modelOptions = await modelPage.locator(".app-gpu-options").innerText();
  assert.match(modelOptions, /6 × RTX 5080/);
  assert.match(modelOptions, /5 × RTX 4090/);
  await capture(modelPage, "customer-model-first-after-light-1440", { fullPage: true });
  const modelChecks = { real_multi_gpu_configs: true };
  result.pages.push({ name: "customer-model-first-interaction", url: "<public>/apps/deploy?app=vllm-cuda", events: modelEvents, checks: modelChecks, screenshot: "customer-model-first-after-light-1440.png" });
  if (modelEvents.length) result.failures.push(`customer-model-first: ${JSON.stringify(modelEvents.slice(0, 4))}`);
  await modelPage.close();

  // Actionable expired-session state (mocked response; the real customer
  // session remains valid for the audit).
  const sessionPage = await customerContext.newPage();
  await sessionPage.route("**/api/v1/dashboard", (route) =>
    route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ error: "AUTH_REQUIRED", message: "Sign in to continue" }),
    }),
  );
  await sessionPage.goto(`${PUBLIC_URL}/dashboard`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await sessionPage.getByText("Sign in required", { exact: true }).waitFor({ timeout: 20_000 });
  const sessionText = await sessionPage.locator("body").innerText();
  assert.match(sessionText, /Your session has expired/);
  result.error_handling = { expired_authentication: true };
  await sessionPage.close();
  await customerContext.close();

  // Unauthorized customer on the private administration origin must still be
  // rejected by the backend authorization check.
  const unauthorizedContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const unauthorized = await unauthorizedContext.newPage();
  const unauthorizedEvents = [];
  attach(unauthorized, unauthorizedEvents);
  await login(unauthorized, PRIVATE_ADMIN_URL, customer);
  await unauthorized.goto(`${PRIVATE_ADMIN_URL}/admin`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await unauthorized.getByText("Administrator access required", { exact: true }).waitFor({ timeout: 30_000 });
  const adminDenied = await unauthorized.evaluate(async () => {
    const response = await fetch("/api/v1/admin/overview", { credentials: "same-origin" });
    const body = await response.json().catch(() => ({}));
    return { status: response.status, code: body.error };
  });
  assert.equal(adminDenied.status, 403);
  assert.equal(adminDenied.code, "ADMIN_REQUIRED");
  result.authorization = { customer_admin_denied: true };
  await unauthorizedContext.close();

  // Public origin must continue to deny administration endpoints. The public
  // admin workspace link must instead point at the private origin.
  const publicAdmin = await fetch(`${PUBLIC_URL}/api/v1/admin/overview`);
  assert.equal(publicAdmin.status, 404);
  const publicAdminPageResponse = await fetch(`${PUBLIC_URL}/admin`);
  assert.equal(publicAdminPageResponse.status, 404);
  result.authorization.public_admin_endpoints_denied = true;

  const publicAdminContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const publicAdminLogin = await publicAdminContext.newPage();
  await login(publicAdminLogin, PUBLIC_URL, admin);
  const operationsLink = publicAdminLogin.getByRole("link", { name: /Operations/ }).first();
  const linkHref = await operationsLink.getAttribute("href");
  const linkTarget = await operationsLink.getAttribute("target");
  assert.equal(linkHref, `${PRIVATE_ADMIN_URL}/admin`);
  assert.equal(linkTarget, null);
  assert.equal(await operationsLink.locator(".app-nav-external").count(), 0);
  result.authorization.public_admin_link_target = linkHref.replace(PRIVATE_ADMIN_URL, "<private-admin>");
  result.authorization.public_admin_link_same_tab = true;
  await publicAdminLogin.goto(`${PUBLIC_URL}/dashboard`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await publicAdminLogin.evaluate(() => { window.history.pushState({}, "", "/admin"); window.dispatchEvent(new PopStateEvent("popstate")); });
  await publicAdminLogin.getByText("Private infrastructure access", { exact: true }).waitFor({ timeout: 20_000 });
  result.authorization.public_stale_admin_route_guided = true;
  await publicAdminContext.close();

  // Private administrator: Operations page, all tabs, support queue, real data.
  const adminContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const adminPage = await adminContext.newPage();
  const adminEvents = [];
  attach(adminPage, adminEvents);
  await login(adminPage, PRIVATE_ADMIN_URL, admin);
  const overviewResponse = adminPage.waitForResponse((response) => response.url().endsWith("/api/v1/admin/overview") && response.request().method() === "GET");
  await adminPage.goto(`${PRIVATE_ADMIN_URL}/admin`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  assert.equal((await overviewResponse).status(), 200);
  await adminPage.locator(".admin-page").waitFor({ timeout: 40_000 });
  await adminPage.getByRole("heading", { name: "Operations", exact: true }).waitFor({ timeout: 30_000 });
  await adminPage.waitForTimeout(700);
  const adminBody = await adminPage.locator("body").innerText();
  assert.match(adminBody, /4\s*\/\s*4/);
  assert.match(adminBody, /Hosts online/i);
  await capture(adminPage, "admin-operations-after-light-1440");
  const adminTabs = ["Fleet & health", "Model cache", "Customers", "Instances", "Pricing", "Templates", "Events", "Support"];
  for (const tab of adminTabs) {
    await adminPage.getByRole("tab", { name: new RegExp(`^${tab.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`) }).click();
    if (tab === "Support") await adminPage.locator(".admin-support").waitFor({ timeout: 30_000 });
    await adminPage.waitForTimeout(600);
    const tabBody = await adminPage.locator("body").innerText();
    assert.doesNotMatch(tabBody, /Something went wrong|The request could not be completed/i);
  }
  await adminPage.getByRole("tab", { name: /^Fleet & health/ }).click();
  await setTheme(adminPage, "dark");
  await capture(adminPage, "admin-operations-after-dark-1440");
  result.pages.push({ name: "administrator-operations", url: "<private-admin>/admin", events: adminEvents, checks: { hosts_online_4_of_4: true, all_tabs_loaded: true }, screenshot: "admin-operations-after-light-1440.png" });
  if (adminEvents.length) result.failures.push(`administrator-operations: ${JSON.stringify(adminEvents.slice(0, 4))}`);

  const supportQueuePage = await adminContext.newPage();
  const supportQueueEvents = [];
  attach(supportQueuePage, supportQueueEvents);
  const supportResponse = supportQueuePage.waitForResponse((response) => response.url().includes("/api/v1/admin/support/tickets") && response.status() === 200);
  await supportQueuePage.goto(`${PRIVATE_ADMIN_URL}/admin?tab=support`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  assert.equal((await supportResponse).status(), 200);
  await supportQueuePage.locator(".admin-support").waitFor({ timeout: 30_000 });
  await supportQueuePage.getByText("Ticket queue", { exact: false }).waitFor({ timeout: 20_000 });
  await capture(supportQueuePage, "admin-support-queue-after-light-1440");
  result.pages.push({ name: "administrator-support-queue", url: "<private-admin>/admin?tab=support", events: supportQueueEvents, checks: { ticket_queue_loaded: true }, screenshot: "admin-support-queue-after-light-1440.png" });
  if (supportQueueEvents.length) result.failures.push(`administrator-support-queue: ${JSON.stringify(supportQueueEvents.slice(0, 4))}`);
  await supportQueuePage.close();
  await adminContext.close();

  // Actionable empty, backend-failure and temporary-connection states.
  const errorContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const emptyPage = await errorContext.newPage();
  await emptyPage.route("**/api/v1/public/offers*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        offers: [], count: 0,
        fleet: { qualified_gpu_count: 0, available_gpu_count: 0, hosts_with_offers: 0 },
        filters: { models: [], locations: [], sort: ["recommended", "price", "vram", "capacity"] },
        access: "private-internal-testing",
        generated_at: "2026-12-20T00:00:00Z",
      }),
    }),
  );
  await emptyPage.route("**/api/v1/public/templates*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ offer_id: null, gpu_count: null, generated_at: "2026-12-20T00:00:00Z", templates: [] }),
    }),
  );
  await emptyPage.goto(`${PUBLIC_URL}/gpus`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await emptyPage.getByText("No GPU offers are currently published", { exact: false }).waitFor({ timeout: 20_000 });
  result.error_handling.empty_inventory = true;
  await emptyPage.close();

  const backendPage = await errorContext.newPage();
  await backendPage.route("**/api/v1/public/offers*", (route) =>
    route.fulfill({
      status: 500,
      contentType: "application/json",
      body: JSON.stringify({ error: "INTERNAL_ERROR", message: "The request could not be completed", request_id: "abcdef123456" }),
    }),
  );
  await backendPage.route("**/api/v1/public/templates*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ offer_id: null, gpu_count: null, generated_at: "2026-12-20T00:00:00Z", templates: [] }),
    }),
  );
  await backendPage.goto(`${PUBLIC_URL}/gpus`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await backendPage.getByText("Service temporarily unavailable", { exact: true }).waitFor({ timeout: 20_000 });
  const backendText = await backendPage.locator("body").innerText();
  assert.match(backendText, /Reference: abcdef123456/);
  result.error_handling.backend_failure_reference = true;
  await backendPage.close();

  const connectionPage = await errorContext.newPage();
  await connectionPage.route("**/api/v1/public/offers*", (route) => route.abort("failed"));
  await connectionPage.route("**/api/v1/public/templates*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ offer_id: null, gpu_count: null, generated_at: "2026-12-20T00:00:00Z", templates: [] }),
    }),
  );
  await connectionPage.goto(`${PUBLIC_URL}/gpus`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await connectionPage.getByText("Connection problem", { exact: true }).waitFor({ timeout: 20_000 });
  assert.match(await connectionPage.locator("body").innerText(), /could not be reached/);
  result.error_handling.temporary_connection = true;
  await connectionPage.close();
  await errorContext.close();

  result.completed_at = Math.floor(Date.now() / 1000);
  result.passed = result.failures.length === 0;
} catch (error) {
  result.failures.push(String(error).slice(0, 1200));
  result.completed_at = Math.floor(Date.now() / 1000);
  result.passed = false;
} finally {
  await browser.close();
  fs.writeFileSync(outputPath, `${JSON.stringify(result, null, 2)}\n`, "utf8");
}

if (!result.passed) {
  console.error(JSON.stringify({ passed: false, failures: result.failures, output: outputPath }, null, 2));
  process.exit(1);
}
console.log(JSON.stringify({ passed: true, pages: result.pages.length, screenshots: result.screenshots.length, output: outputPath }));
