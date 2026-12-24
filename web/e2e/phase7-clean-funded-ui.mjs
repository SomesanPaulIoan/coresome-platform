import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_PHASE7_UI_URL ?? "http://127.0.0.1:4174").replace(/\/$/, "");
const evidenceDir = path.join(repoRoot, "docs", "evidence", "phase7");
const screenshotDir = path.join(evidenceDir, "screenshots");
fs.mkdirSync(screenshotDir, { recursive: true });
const now = new Date().toISOString();

const forbidden = [
  "simulated balance", "simulated credit", "simulated funding",
  "simulated payment", "simulated pricing", "simulated test",
  "test balance", "test credit", "demo wallet", "mock payment",
  "test funding mode",
];

const evidence = {
  phase: "7-simulated-funding-removal-browser",
  mode: "generated-production-bundle-with-mocked-api",
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};

function assertClean(text, label) {
  const lowered = String(text).toLowerCase();
  for (const term of forbidden) {
    assert.equal(lowered.includes(term), false, `${label} contains ${term}`);
  }
}

function scanBundle(directory) {
  if (!fs.existsSync(directory)) return 0;
  let count = 0;
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const full = path.join(directory, entry.name);
    if (entry.isDirectory()) count += scanBundle(full);
    else if (/\.(js|css|html)$/.test(entry.name)) {
      assertClean(fs.readFileSync(full, "utf8"), `bundle ${path.relative(repoRoot, full)}`);
      count += 1;
    }
  }
  return count;
}

const customer = {
  id: "usr-clean", email: "customer@example.test", display_name: "Clean Customer",
  role: "customer", status: "APPROVED", email_verified: true, can_deploy: true,
  theme_preference: "dark", created_at: now, approved_at: now, last_login_at: now,
};
const admin = {
  id: "usr-admin", email: "owner@example.test", display_name: "Owner",
  role: "admin", status: "APPROVED", email_verified: true, can_deploy: true,
  theme_preference: "light", created_at: now, approved_at: now, last_login_at: now,
};

const billing = {
  currency: "USD",
  notice: "Paid service credits and active promotional grants are the only customer funding sources.",
  paid_balance_usd: 25,
  promotional_balance_usd: 10,
  balance_usd: 35,
  available_after_open_usage_usd: 34.5,
  open_usage_usd: 0.5,
  current_spending_rate_usd: 0.35,
  current_spending_totals: { per_minute_usd: 0.005833, per_hour_usd: 0.35, per_24h_usd: 8.4, per_30d_usd: 252 },
  billable_reservation_count: 1,
  estimated_remaining_seconds: 354857,
  estimated_remaining_hours: 98.57,
  additional_storage_rates: {
    per_gib_month_usd: 0.03, per_gib_30d_usd: 0.03, per_gib_720h_usd: 0.03,
    per_gib_24h_usd: 0.001, per_gib_hour_usd: 0.00004167, per_gib_minute_usd: 0.00000069,
    hours_per_month: 720, days_per_month: 30,
  },
  real: {
    checkout_allowed: false,
    balance_usd: 25, balance_exact_usd: "25.00000000",
    promotional_balance_usd: 10, promotional_balance_exact_usd: "10.00000000",
    spendable_balance_usd: 35, spendable_balance_exact_usd: "35.00000000",
    pending_usage_usd: 0.5, available_after_open_usage_usd: 34.5,
    available_exact_usd: "34.50000000", paid_available_after_open_usage_usd: 24.5,
    current_spending_rate_usd: 0.35, estimated_remaining_seconds: 354857,
    low_balance: false, low_balance_threshold_usd: 5,
    gpu_spending_30d_usd: 0.5, storage_spending_30d_usd: 0,
    usage_chart: [{ date: now.slice(0, 10), purchases_usd: 25, gpu_usage_usd: 0.5, storage_usage_usd: 0, other_usd: 0 }],
    transactions: [
      { id: "led-1", entry_type: "CREDIT_PURCHASE", amount_usd: 25, amount_exact: "25.00000000", balance_after_usd: 25, balance_after_exact: "25.00000000", reference_type: "payment_order", reference_id: "order-1", description: "Verified paid credit purchase", created_at: now },
      { id: "led-2", entry_type: "GPU_USAGE", amount_usd: -0.5, amount_exact: "-0.50000000", balance_after_usd: 24.5, balance_after_exact: "24.50000000", reference_type: "usage_snapshot", reference_id: "usage-1", description: "GPU usage for clean instance", created_at: now },
    ],
    promotional_transactions: [
      { id: "promo-1", grant_id: "grant-1", entry_type: "GRANT", amount_usd: 10, amount_exact_usd: "10.00000000", balance_after_usd: 10, balance_after_exact_usd: "10.00000000", reference_type: "invitation", reference_id: "invite-hash", description: "Promotional credit grant", created_at: now },
    ],
    payment_orders: [], invoices: [], refunds: [], disputes: [], billing_profiles: [],
  },
  usage: [{
    id: "usage-1", deployment_id: "dep-clean", deployment_name: "Clean Instance",
    started_at: now, stopped_at: null, billable_seconds: 3700, gpu_seconds: 3700,
    gpu_count: 1, gpu_models: ["NVIDIA GeForce RTX 4090"], vcpus: 8,
    memory_mb: 24576, storage_gb: 20, cost_usd: 0.5, charge_kind: "COMPUTE_RUNNING", open: true,
  }],
};

const overview = {
  generated_at: now,
  summary: {
    account_status: "APPROVED", can_deploy: true, running_instances: 1,
    active_instances: 1, compute_active_instances: 1, stopped_workspaces: 0,
    reserved_gpus: 1, retained_storage_gb: 0, balance_usd: 35,
    open_usage_usd: 0.5, available_after_open_usage_usd: 34.5,
    current_spending_rate_usd: 0.35, estimated_remaining_seconds: 354857,
    paid_balance_usd: 25, promotional_balance_usd: 10, support_unread_count: 0,
  },
  recent_instances: [], recent_activity: [], notifications: [],
};

const adminOverview = {
  generated_at: now,
  infrastructure: {
    summary: { hosts_online: 4, hosts_total: 4 },
    standard_package: { hardware_qualified_gpus: 20, rentable_gpus: 20, currently_available_gpus: 20, capacity_shortfall: 0 },
    operations: {}, locations: [], hosts: [], gpus: [], standard_capacity: [], model_cache: [],
  },
  customers: [{
    id: "usr-clean", email: "customer@example.test", display_name: "Clean Customer",
    role: "customer", status: "APPROVED", email_verified: true,
    paid_balance_usd: 25, promotional_balance_usd: 10, spendable_balance_usd: 35,
    created_at: now, approved_at: now, suspension_reason: null,
  }],
  instances: [], pricing: [],
  standard_package_policy: { vcpus_per_gpu: 8, ram_ratio_to_nominal_vram: 1, included_storage_gib_per_gpu: 20, additional_storage_gib_month_usd: 0.03, policy_version: 1, updated_at: now },
  templates: [], security_events: [],
  support: { total_tickets: 0, active_tickets: 0, unread_tickets: 0 },
  launch_state: { public_access: false, public_launch_blocked: true, blockers: ["owner gates"] },
};

const promotions = {
  generated_at: now, campaigns: [],
  totals: { campaigns: 0, enabled_campaigns: 0, invitations: 0, redeemed: 0, approved_redemptions: 0, grants: 0, initial_credit_usd: 0, remaining_credit_usd: 0, consumed_credit_usd: 0, expired_credit_usd: 0 },
  policy: { initial_campaign_default: "disabled", suggested_credit_usd: 10, one_initial_grant_per_account: true, withdrawable: false, transferable: false, cash_refundable: false, paid_credit_conversion: false, use_expiring_credit_first: true },
};

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true, args: ["--no-sandbox", "--no-proxy-server"],
});

async function mockApi(context, user) {
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const json = (body) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname === "/api/v1/auth/session") return json({ authenticated: true, user });
    if (pathname === "/api/v1/account/notifications") return json({ unread_count: 0, items: [] });
    if (pathname === "/api/v1/account/preferences") return json({ ok: true });
    if (pathname === "/api/v1/dashboard") return json(overview);
    if (pathname === "/api/v1/billing/summary") return json(billing);
    if (pathname === "/api/v1/billing/options") return json({
      payments_enabled: false, checkout_enabled: false, checkout_scope: "all_approved_accounts",
      provider: "revolut", api_version: "2025-12-04", currency: "USD",
      minimum_credit_usd: "5.00", maximum_credit_usd: "10000.00",
      suggested_credit_usd: ["10.00", "25.00", "50.00"], low_balance_threshold_usd: "5.00",
      terms_version: "draft", privacy_version: "draft", invoicing_enabled: false,
      fiscal_review_pending: true, countries: [], romanian_counties: [],
      legal_company: { legal_name: "ZECE LA GRILE S.R.L.", tax_id: "53193948", trade_registry_number: "J2025100876005", registered_address: "Bistrița, România", country_code: "RO" },
    });
    if (pathname === "/api/v1/billing/profiles") return json({ profiles: [] });
    if (pathname === "/api/v1/admin/overview") return json(adminOverview);
    if (pathname === "/api/v1/admin/promotions") return json(promotions);
    return json({});
  });
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 5; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(80);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

try {
  evidence.bundle_files_scanned = scanBundle(path.join(repoRoot, "web", "dist"));
  evidence.checks.generated_bundle_clean = evidence.bundle_files_scanned > 0;

  const customerContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await mockApi(customerContext, customer);
  const customerPage = await customerContext.newPage();
  customerPage.on("pageerror", (error) => evidence.browser_events.push(String(error)));
  await customerPage.goto(`${base}/dashboard`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await customerPage.getByText("Spendable credit", { exact: true }).waitFor();
  const dashboardText = await customerPage.locator("body").innerText();
  assert.match(dashboardText, /25\.00 paid/);
  assert.match(dashboardText, /10\.00 promotional/);
  assertClean(dashboardText, "customer dashboard");
  await setTheme(customerPage, "light");
  await customerPage.screenshot({ path: path.join(screenshotDir, "customer-dashboard-light-desktop.png"), fullPage: true });
  evidence.screenshots.push("customer-dashboard-light-desktop.png");
  evidence.checks.customer_dashboard_real_and_promotional = true;

  await customerPage.goto(`${base}/dashboard/billing`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await customerPage.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor();
  const billingText = await customerPage.locator("body").innerText();
  assert.match(billingText, /Spendable USD credit/);
  assert.match(billingText, /25\.00 paid/);
  assert.match(billingText, /10\.00 promotional/);
  assert.equal(await customerPage.getByRole("button", { name: "Credit purchases paused" }).isVisible(), true);
  assertClean(billingText, "customer billing");
  await setTheme(customerPage, "dark");
  await customerPage.setViewportSize({ width: 390, height: 844 });
  assert.equal(await customerPage.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await customerPage.screenshot({ path: path.join(screenshotDir, "customer-billing-dark-mobile.png"), fullPage: true });
  evidence.screenshots.push("customer-billing-dark-mobile.png");
  evidence.checks.customer_billing_clean_and_mobile = true;
  await customerContext.close();

  const adminContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await mockApi(adminContext, admin);
  const adminPage = await adminContext.newPage();
  adminPage.on("pageerror", (error) => evidence.browser_events.push(String(error)));
  await adminPage.goto(`${base}/admin?tab=accounts`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await adminPage.getByText("Spendable credit", { exact: true }).waitFor();
  const accountsText = await adminPage.locator("body").innerText();
  assert.match(accountsText, /\$35\.00/);
  assertClean(accountsText, "admin accounts");
  assert.equal(await adminPage.getByRole("button", { name: /Credit/ }).count(), 0);
  await adminPage.screenshot({ path: path.join(screenshotDir, "admin-accounts-light-desktop.png"), fullPage: true });
  evidence.screenshots.push("admin-accounts-light-desktop.png");
  evidence.checks.admin_accounts_has_no_credit_generation_control = true;

  await adminPage.goto(`${base}/admin?tab=promotions`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await adminPage.getByRole("heading", { name: "Invitations & promotions", exact: true }).waitFor();
  const promoText = await adminPage.locator("body").innerText();
  assertClean(promoText, "admin promotions");
  await setTheme(adminPage, "dark");
  await adminPage.setViewportSize({ width: 390, height: 844 });
  assert.equal(await adminPage.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await adminPage.screenshot({ path: path.join(screenshotDir, "admin-promotions-dark-mobile.png"), fullPage: true });
  evidence.screenshots.push("admin-promotions-dark-mobile.png");
  evidence.checks.admin_promotions_clean_and_mobile = true;
  await adminContext.close();

  evidence.checks.zero_page_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
} finally {
  await browser.close();
  fs.mkdirSync(evidenceDir, { recursive: true, mode: 0o700 });
  fs.writeFileSync(path.join(evidenceDir, "browser-regression.json"), JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({ passed: true, checks: evidence.checks, bundle_files_scanned: evidence.bundle_files_scanned }));
