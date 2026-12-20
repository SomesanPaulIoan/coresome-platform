import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const publicUrl = (
  process.env.CORESOME_ADMIN_NAV_PUBLIC_URL ?? "https://31.97.46.227:8443"
).replace(/\/$/, "");
const privateUrl = (
  process.env.CORESOME_ADMIN_NAV_PRIVATE_URL ??
  "http://100.119.169.43:8443"
).replace(/\/$/, "");
const adminPath =
  process.env.CORESOME_ADMIN_NAV_ADMIN_ACCOUNT ??
  "/tmp/coresome-phase3a-accounts-5ed72a7/admin.account.json";
const customerPath =
  process.env.CORESOME_ADMIN_NAV_CUSTOMER_ACCOUNT ??
  "/tmp/phase3c-browser-account-a.json";
const screenshotDir =
  process.env.CORESOME_ADMIN_NAV_SCREENSHOT_DIR ??
  path.join(repoRoot, "screenshots/phase3d1-admin-navigation/after");
const outputPath =
  process.env.CORESOME_ADMIN_NAV_OUTPUT ??
  path.join(repoRoot, "docs/evidence/phase3d1-admin-navigation.json");
const admin = JSON.parse(fs.readFileSync(adminPath, "utf8"));
const customer = JSON.parse(fs.readFileSync(customerPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const result = {
  phase: "3d1-admin-navigation-regression",
  started_at: Math.floor(Date.now() / 1000),
  completed_at: null,
  passed: false,
  credentials_recorded: false,
  browser_events: [],
  checks: {},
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

async function capture(page, name, fullPage = true) {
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
  for (let attempt = 0; attempt < 5; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(120);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

async function fillLogin(page, account) {
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

function isAdminUrl(url) {
  return (
    url.origin === privateUrl &&
    url.pathname === "/admin" &&
    url.searchParams.get("tab") !== "support"
  );
}

function isSupportUrl(url) {
  return (
    url.origin === privateUrl &&
    url.pathname === "/admin" &&
    url.searchParams.get("tab") === "support"
  );
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  attach(page);

  // Sign in on the public customer origin without a private-origin session.
  await page.goto(`${publicUrl}/login`, { waitUntil: "domcontentloaded" });
  await fillLogin(page, admin);
  await page.waitForURL((url) => url.origin === publicUrl && url.pathname === "/dashboard");
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });

  const operationsLink = page
    .locator(".app-admin-nav")
    .getByRole("link", { name: "Operations", exact: true });
  await operationsLink.waitFor();
  assert.equal(await operationsLink.getAttribute("target"), null);
  assert.equal(await operationsLink.locator(".app-nav-external").count(), 0);
  result.checks.operations_link_same_tab = true;
  result.checks.external_window_icon_removed = true;

  // The cross-origin click must replace the current page, not create a popup.
  const publicPageCount = context.pages().length;
  await Promise.all([
    page.waitForURL(
      (url) =>
        url.origin === privateUrl &&
        url.pathname === "/login" &&
        url.searchParams.get("next") === "/admin",
      { timeout: 30_000 },
    ),
    operationsLink.click(),
  ]);
  assert.equal(context.pages().length, publicPageCount);
  result.checks.customer_to_operations_same_tab = true;

  // The private origin keeps its own cookie and login; post-login redirect
  // returns to the protected destination without leaking the public cookie.
  const loginResponse = page.waitForResponse(
    (response) =>
      response.url() === `${privateUrl}/api/v1/auth/login` &&
      response.request().method() === "POST",
  );
  await fillLogin(page, admin);
  assert.equal((await loginResponse).status(), 200);
  await page.waitForURL(isAdminUrl, { timeout: 30_000 });
  await page.locator(".admin-page").waitFor({ timeout: 40_000 });
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Infrastructure locations" }).waitFor();
  assert.equal(await page.locator(".admin-support").count(), 0);
  const adminNav = page.locator("#app-sidebar nav[aria-label='Administration navigation']");
  assert.equal(
    await adminNav.getByRole("link", { name: "Operations", exact: true }).getAttribute("aria-current"),
    "page",
  );
  result.checks.private_login_returns_to_operations = true;
  result.checks.operations_renders_infrastructure = true;
  result.checks.operations_sidebar_active = true;

  await setTheme(page, "light");
  await capture(page, "operations-light-1440");

  const supportResponsePromise = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/admin/support/tickets?") &&
      response.request().method() === "GET" &&
      response.status() === 200,
  );
  await adminNav
    .getByRole("link", { name: "Support queue", exact: true })
    .click();
  await page.waitForURL(isSupportUrl);
  const supportResponse = await supportResponsePromise;
  const supportPayload = await supportResponse.json();
  assert.ok(Array.isArray(supportPayload.tickets));
  assert.ok(supportPayload.tickets.length > 0);
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Ticket queue" }).waitFor();
  await page.locator(".admin-support-ticket").first().waitFor();
  assert.match(
    await page.locator(".admin-support-queue").innerText(),
    new RegExp(supportPayload.tickets[0].subject.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
  );
  assert.equal(
    await adminNav.getByRole("link", { name: "Support queue", exact: true }).getAttribute("aria-current"),
    "page",
  );
  assert.equal(
    await adminNav.getByRole("link", { name: "Operations", exact: true }).getAttribute("aria-current"),
    null,
  );
  result.checks.operations_to_support_queue = true;
  result.checks.support_queue_renders_real_ticket = true;
  result.checks.support_sidebar_active = true;
  result.support_ticket_count = supportPayload.tickets.length;
  await capture(page, "support-queue-light-1440");

  await setTheme(page, "dark");
  await capture(page, "support-queue-dark-1440");
  await Promise.all([
    page.waitForURL(isAdminUrl),
    adminNav.getByRole("link", { name: "Operations", exact: true }).click(),
  ]);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Infrastructure locations" }).waitFor();
  assert.equal(await page.locator(".admin-support").count(), 0);
  assert.equal(
    await adminNav.getByRole("link", { name: "Operations", exact: true }).getAttribute("aria-current"),
    "page",
  );
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await capture(page, "operations-dark-1440");
  result.checks.support_queue_to_operations = true;
  result.checks.theme_preserved_between_admin_pages = true;

  // Browser history must restore the previously rendered admin page.
  await page.goBack();
  await page.waitForURL(isSupportUrl);
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.locator(".admin-support-ticket").first().waitFor();
  await page.goForward();
  await page.waitForURL(isAdminUrl);
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Infrastructure locations" }).waitFor();
  result.checks.browser_back_forward = true;

  // Direct URLs and reloads are authoritative.
  await page.goto(`${privateUrl}/admin?tab=support`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.locator(".admin-support-ticket").first().waitFor();
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.locator(".admin-support-ticket").first().waitFor();
  assert.equal(
    await adminNav.getByRole("link", { name: "Support queue", exact: true }).getAttribute("aria-current"),
    "page",
  );
  await page.goto(`${privateUrl}/admin`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  assert.equal(
    await adminNav.getByRole("link", { name: "Operations", exact: true }).getAttribute("aria-current"),
    "page",
  );
  result.checks.direct_navigation_and_refresh = true;

  // Customer Workspace remains in the same tab and uses the customer shell.
  const privatePageCount = context.pages().length;
  await Promise.all([
    page.waitForURL(
      (url) => url.origin === privateUrl && url.pathname === "/dashboard",
    ),
    adminNav
      .getByRole("link", { name: "Customer workspace", exact: true })
      .click(),
  ]);
  assert.equal(context.pages().length, privatePageCount);
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });
  await page.getByRole("heading", { name: /Welcome back/ }).waitFor({ timeout: 30_000 });
  await page.waitForTimeout(500);
  assert.equal(await page.locator("#app-sidebar nav[aria-label='Administration navigation']").count(), 0);
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await capture(page, "customer-workspace-dark-1440");
  result.checks.administration_to_customer_workspace_same_tab = true;
  result.checks.theme_preserved_to_customer_workspace = true;
  await context.close();

  // Unauthorized customers remain rejected on the private origin.
  const deniedContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const deniedPage = await deniedContext.newPage();
  await deniedPage.goto(`${privateUrl}/login`, { waitUntil: "domcontentloaded" });
  await fillLogin(deniedPage, customer);
  await deniedPage.waitForURL((url) => url.origin === privateUrl && url.pathname === "/dashboard");
  assert.doesNotMatch(await deniedPage.locator(".app-sidebar").innerText(), /Administration/);
  await deniedPage.goto(`${privateUrl}/admin?tab=support`, { waitUntil: "domcontentloaded" });
  await deniedPage.getByText("Administrator access required", { exact: true }).waitFor({ timeout: 30_000 });
  const denied = await deniedPage.evaluate(async () => {
    const overview = await fetch("/api/v1/admin/overview", { credentials: "same-origin" });
    const tickets = await fetch("/api/v1/admin/support/tickets", { credentials: "same-origin" });
    const overviewBody = await overview.json().catch(() => ({}));
    const ticketBody = await tickets.json().catch(() => ({}));
    return {
      overview_status: overview.status,
      overview_error: overviewBody.error,
      tickets_status: tickets.status,
      tickets_error: ticketBody.error,
    };
  });
  assert.deepEqual(denied, {
    overview_status: 403,
    overview_error: "ADMIN_REQUIRED",
    tickets_status: 403,
    tickets_error: "ADMIN_REQUIRED",
  });
  result.checks.unauthorized_customer_rejected = true;
  await deniedContext.close();

  // Public reverse-proxy restrictions remain unchanged.
  const publicAdminPage = await fetch(`${publicUrl}/admin`);
  const publicAdminApi = await fetch(`${publicUrl}/api/v1/admin/overview`);
  const publicSupportApi = await fetch(`${publicUrl}/api/v1/admin/support/tickets`);
  assert.equal(publicAdminPage.status, 404);
  assert.equal(publicAdminApi.status, 404);
  assert.equal(publicSupportApi.status, 404);
  result.checks.public_admin_404_preserved = true;

  assert.equal(result.browser_events.length, 0, JSON.stringify(result.browser_events.slice(0, 4)));
  result.completed_at = Math.floor(Date.now() / 1000);
  result.passed = true;
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + "\n", { mode: 0o600 });
  console.log(JSON.stringify({ output: outputPath, passed: true, checks: Object.keys(result.checks).length }));
} finally {
  await browser.close();
}
