import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const baseUrl = (
  process.env.CORESOME_PUBLIC_ADMIN_URL ?? "http://127.0.0.1:4173"
).replace(/\/$/, "");
const outputDir = path.join(repoRoot, "docs/evidence/public-admin-access");
fs.mkdirSync(outputDir, { recursive: true, mode: 0o700 });

const now = "2026-12-25T17:00:00Z";
const evidence = {
  suite: "public-admin-access",
  origin: baseUrl,
  checked_at: new Date().toISOString(),
  credentials_recorded: false,
  passed: false,
  checks: {},
  browser_events: [],
};

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 5; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(80);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

function session(role) {
  const admin = role === "admin";
  return {
    authenticated: Boolean(role),
    user: role
      ? {
          id: admin ? "usr-admin" : "usr-customer",
          email: admin ? "owner@coresome.test" : "customer@coresome.test",
          display_name: admin ? "Owner" : "Customer Tester",
          role,
          status: "APPROVED",
          email_verified: true,
          can_deploy: true,
          // The frontend must ignore stale private-origin configuration.
          admin_origin: admin ? "https://private-admin.invalid" : null,
          created_at: now,
          approved_at: now,
          last_login_at: now,
        }
      : null,
  };
}

const dashboard = {
  generated_at: now,
  summary: {
    account_status: "APPROVED",
    can_deploy: true,
    running_instances: 0,
    active_instances: 0,
    reserved_gpus: 0,
    balance_usd: 125,
    open_usage_usd: 0,
    available_after_open_usage_usd: 125,
    current_spending_rate_usd: 0,
    estimated_remaining_seconds: null,
    support_unread_count: 0,
  },
  recent_instances: [],
  recent_activity: [],
  notifications: [],
};

const billing = {
  currency: "USD",
  notice: "",
  paid_balance_usd: 125,
  promotional_balance_usd: 0,
  balance_usd: 125,
  available_after_open_usage_usd: 125,
  open_usage_usd: 0,
  current_spending_rate_usd: 0,
  current_spending_totals: {
    per_minute_usd: 0,
    per_hour_usd: 0,
    per_24h_usd: 0,
    per_30d_usd: 0,
  },
  billable_reservation_count: 0,
  estimated_remaining_seconds: null,
  estimated_remaining_hours: null,
  additional_storage_rates: {
    per_gib_month_usd: 0.03,
    per_gib_30d_usd: 0.03,
    per_gib_720h_usd: 0.03,
    per_gib_24h_usd: 0.001,
    per_gib_hour_usd: 0.00004167,
    per_gib_minute_usd: 0.000000694,
    hours_per_month: 720,
    days_per_month: 30,
  },
  real: { available: false },
  usage: [],
};

const adminOverview = {
  generated_at: now,
  infrastructure: {
    summary: { hosts_online: 4, hosts_total: 4 },
    standard_package: {
      hardware_qualified_gpus: 20,
      rentable_gpus: 17,
      currently_available_gpus: 20,
      capacity_shortfall: 3,
    },
    operations: {},
    locations: [],
    hosts: [],
    gpus: [],
    standard_capacity: [],
    model_cache: [],
  },
  customers: [],
  instances: [],
  pricing: [],
  standard_package_policy: {
    vcpus_per_gpu: 8,
    ram_ratio_to_nominal_vram: 1,
    included_storage_gib_per_gpu: 20,
    additional_storage_gib_month_usd: 0.03,
    policy_version: 1,
    updated_at: now,
  },
  templates: [],
  security_events: [],
  support: { total_tickets: 0, active_tickets: 0, unread_tickets: 0 },
  launch_state: {
    public_access: false,
    public_launch_blocked: true,
    blockers: ["unchanged test gate"],
  },
};

async function mockApi(context, options) {
  const state = {
    stepUpRequired: Boolean(options.stepUpRequired),
    stepUpAttempts: 0,
    successfulStepUps: 0,
    invitesCreated: 0,
  };
  await context.route("**/favicon.ico", (route) =>
    route.fulfill({ status: 204, body: "" }),
  );
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const ok = (body) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(body),
      });
    if (pathname === "/api/v1/auth/session") return ok(session(options.role));
    if (pathname === "/api/v1/account/notifications") {
      return ok({ unread_count: 0, items: [] });
    }
    if (pathname === "/api/v1/account/preferences") return ok({ ok: true });
    if (pathname === "/api/v1/dashboard") return ok(dashboard);
    if (pathname === "/api/v1/billing/summary") return ok(billing);
    if (pathname === "/api/v1/auth/logout" && request.method() === "POST") {
      return ok({ logged_out: true });
    }
    if (pathname === "/api/v1/admin/mfa/step-up" && request.method() === "POST") {
      state.stepUpAttempts += 1;
      const body = request.postDataJSON?.() ?? {};
      if (body.mfa_code === "123456") {
        state.stepUpRequired = false;
        state.successfulStepUps += 1;
        return ok({ verified_at: Date.now() / 1000, expires_at: Date.now() / 1000 + 600, method: "totp" });
      }
      return route.fulfill({
        status: 401,
        contentType: "application/json",
        body: JSON.stringify({ error: "INVALID_MFA_CODE", message: "The authenticator code is invalid." }),
      });
    }
    if (pathname.startsWith("/api/v1/admin/")) {
      if (options.role !== "admin") {
        return route.fulfill({
          status: 403,
          contentType: "application/json",
          body: JSON.stringify({ error: "ADMIN_REQUIRED", message: "Administrator access is required." }),
        });
      }
      if (state.stepUpRequired) {
        return route.fulfill({
          status: 403,
          contentType: "application/json",
          body: JSON.stringify({
            error: "MFA_STEP_UP_REQUIRED",
            message: "Confirm your administrator MFA to continue this sensitive action.",
            mfa_step_up_required: true,
            mfa_valid_for_seconds: 600,
          }),
        });
      }
      if (pathname === "/api/v1/admin/overview") return ok(adminOverview);
      if (pathname === "/api/v1/admin/invites" && request.method() === "POST") {
        state.invitesCreated += 1;
        return ok({ invite_code: "inv-synthetic-one-time" });
      }
      if (pathname === "/api/v1/admin/support/tickets") {
        return ok({ tickets: [], total: 0, limit: 25, offset: 0, has_more: false, categories: {}, statuses: {} });
      }
    }
    return route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ error: "NOT_FOUND", path: pathname }),
    });
  });
  return state;
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const adminContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const adminState = await mockApi(adminContext, { role: "admin", stepUpRequired: true });
  const page = await adminContext.newPage();
  page.on("console", (message) => {
    if (
      message.type() === "error" &&
      !message.text().startsWith("Failed to load resource:")
    ) {
      evidence.browser_events.push(`console: ${message.text()}`);
    }
  });
  page.on("pageerror", (error) => evidence.browser_events.push(`pageerror: ${error}`));
  page.on("response", (response) => {
    if (response.status() < 400) return;
    const pathname = new URL(response.url()).pathname;
    const expected =
      (pathname === "/api/v1/admin/overview" && response.status() === 403) ||
      (pathname === "/api/v1/admin/invites" && response.status() === 403) ||
      (pathname === "/api/v1/admin/mfa/step-up" && response.status() === 401);
    if (!expected) {
      evidence.browser_events.push(`http:${response.status()}:${pathname}`);
    }
  });

  await page.goto(`${baseUrl}/dashboard`, { waitUntil: "domcontentloaded" });
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });
  const operationsLink = page
    .locator(".app-admin-nav")
    .getByRole("link", { name: "Operations", exact: true });
  assert.equal(await operationsLink.getAttribute("href"), "/admin");
  assert.equal(await operationsLink.getAttribute("target"), null);
  evidence.checks.admin_navigation_visible_and_same_origin = true;

  await operationsLink.click();
  await page.waitForURL(`${baseUrl}/admin`);
  await page.getByRole("heading", { name: "Confirm administrator MFA" }).waitFor({ timeout: 20_000 });
  evidence.checks.stale_session_prompts_for_step_up = true;

  const codeInput = page.getByLabel("Authenticator or recovery code");
  await codeInput.fill("000000");
  await page.getByRole("button", { name: "Confirm and continue" }).click();
  await page.getByText("The authenticator code is invalid.").waitFor();
  assert.equal(await page.getByRole("heading", { name: "Confirm administrator MFA" }).count(), 1);
  evidence.checks.invalid_step_up_code_fails_closed = true;

  await codeInput.fill("123456");
  await page.getByRole("button", { name: "Confirm and continue" }).click();
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor({ timeout: 20_000 });
  assert.equal(adminState.successfulStepUps, 1);
  assert.equal(await page.getByRole("heading", { name: "Confirm administrator MFA" }).count(), 0);
  evidence.checks.step_up_retries_original_request = true;

  await page.getByRole("link", { name: "Support queue", exact: true }).click();
  await page.getByRole("heading", { name: "Support queue", exact: true }).waitFor();
  await page.getByRole("link", { name: "Operations", exact: true }).click();
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  assert.equal(adminState.stepUpAttempts, 2);
  assert.equal(adminState.successfulStepUps, 1);
  evidence.checks.ordinary_navigation_does_not_repeat_mfa = true;

  // A sensitive write inside an already-open modal uses the same session,
  // stacks the global MFA confirmation above it and retries exactly once.
  adminState.stepUpRequired = true;
  await page.getByRole("button", { name: "Invite customer" }).click();
  await page.getByRole("heading", { name: "Create internal invitation" }).waitFor();
  await page.getByLabel("Email restriction (optional)").fill("new@example.test");
  await page.getByRole("button", { name: "Create one-time invitation" }).click();
  await page.getByRole("heading", { name: "Confirm administrator MFA" }).waitFor();
  await page.keyboard.press("Escape");
  assert.equal(await page.getByRole("heading", { name: "Confirm administrator MFA" }).count(), 0);
  assert.equal(await page.getByRole("heading", { name: "Create internal invitation" }).count(), 1);
  evidence.checks.step_up_escape_preserves_underlying_action = true;

  await page.getByRole("button", { name: "Create one-time invitation" }).click();
  await page.getByRole("heading", { name: "Confirm administrator MFA" }).waitFor();
  await codeInput.fill("123456");
  await page.getByRole("button", { name: "Confirm and continue" }).click();
  await page.getByText("Invitation created", { exact: true }).waitFor();
  await page.getByText("inv-synthetic-one-time", { exact: true }).waitFor();
  assert.equal(adminState.invitesCreated, 1);
  assert.equal(adminState.successfulStepUps, 2);
  evidence.checks.sensitive_write_step_up_and_retry = true;
  await page.getByRole("button", { name: "Done", exact: true }).click();

  await setTheme(page, "light");
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await setTheme(page, "dark");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Operations", exact: true }).waitFor();
  assert.equal(
    await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
    false,
  );
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  evidence.checks.desktop_and_mobile_themes_usable = true;
  assert.equal(adminState.successfulStepUps, 2);
  await adminContext.close();

  const customerContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await mockApi(customerContext, { role: "customer", stepUpRequired: false });
  const customerPage = await customerContext.newPage();
  await customerPage.goto(`${baseUrl}/dashboard`, { waitUntil: "domcontentloaded" });
  await customerPage.locator(".overview-page").waitFor();
  assert.equal(await customerPage.locator(".app-admin-nav").count(), 0);
  await customerPage.goto(`${baseUrl}/admin`, { waitUntil: "domcontentloaded" });
  await customerPage.getByText("Administrator access required", { exact: true }).waitFor();
  evidence.checks.customer_navigation_hidden_and_route_denied = true;
  await customerContext.close();

  const anonymousContext = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  await mockApi(anonymousContext, { role: null, stepUpRequired: false });
  const anonymousPage = await anonymousContext.newPage();
  await anonymousPage.goto(`${baseUrl}/admin`, { waitUntil: "domcontentloaded" });
  await anonymousPage.waitForURL((url) => url.pathname === "/login" && url.searchParams.get("next") === "/admin");
  evidence.checks.unauthenticated_route_redirects_to_login = true;
  await anonymousContext.close();

  assert.deepEqual(evidence.browser_events, []);
  evidence.passed = true;
} finally {
  await browser.close();
}

const outputPath = path.join(outputDir, "browser-acceptance.json");
fs.writeFileSync(outputPath, `${JSON.stringify(evidence, null, 2)}\n`, { mode: 0o600 });
console.log(JSON.stringify({ output: outputPath, passed: evidence.passed, checks: Object.keys(evidence.checks).length }));
