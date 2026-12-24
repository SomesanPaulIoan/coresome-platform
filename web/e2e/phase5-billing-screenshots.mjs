import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const screenshotDir = path.join(repoRoot, "screenshots", "phase5_2");
const evidencePath = path.join(repoRoot, "docs", "evidence", "phase5_2", "billing-browser.json");
fs.mkdirSync(screenshotDir, { recursive: true });
fs.mkdirSync(path.dirname(evidencePath), { recursive: true, mode: 0o700 });

const now = new Date().toISOString();
const user = {
  id: "usr-synthetic-phase5",
  email: "billing@example.invalid",
  display_name: "Synthetic Customer",
  role: "admin",
  status: "APPROVED",
  email_verified: true,
  can_deploy: true,
  credit_balance_usd: 0,
  theme_preference: "dark",
  created_at: now,
  approved_at: now,
  last_login_at: now,
  admin_origin: null,
};

const roProfile = {
  id: "bp-ro",
  account_type: "BUSINESS",
  full_name: "Ana Popescu",
  legal_company_name: "Client Demo SRL",
  billing_email: "billing@example.invalid",
  country_code: "RO",
  country_name: "Romania",
  region: "Bistrița-Năsăud",
  city: "Bistrița",
  postal_code: "420000",
  address_line1: "Str. Demo nr. 1",
  address_line2: "",
  tax_id: "12345678",
  vat_id: "",
  trade_registry_number: "J06/1/2026",
  is_default: true,
  created_at: now,
  updated_at: now,
};
const usProfile = {
  ...roProfile,
  id: "bp-us",
  legal_company_name: "Demo Buyer LLC",
  country_code: "US",
  country_name: "United States",
  region: "California",
  city: "San Francisco",
  postal_code: "94107",
  address_line1: "1 Market St",
  tax_id: "US-DEMO-001",
  is_default: false,
};

const invoices = [
  {
    id: "inv-synthetic-1",
    payment_order_id: "pay-synthetic-1",
    status: "ISSUED",
    series: "CORE",
    number: "CORE-0001",
    currency: "RON",
    subtotal: "225.00",
    tax_amount: "0.00",
    total: "225.00",
    tax_treatment: "DEMO_ACCOUNTANT_APPROVED_POLICY",
    issued_at: now,
    download_available: true,
    created_at: now,
  },
];

const orders = [
  {
    id: "pay-synthetic-1",
    merchant_reference: "CORESOME-SYNTHETIC-0001",
    status: "COMPLETED",
    provider_state: "COMPLETED",
    provider_order_id: "rev-synthetic-1",
    requested_credit_usd: "50.00",
    checkout_currency: "RON",
    checkout_subtotal: "225.00",
    tax_amount: "0.00",
    checkout_total: "225.00",
    tax_treatment: "DEMO_ACCOUNTANT_APPROVED_POLICY",
    exchange_rate: "4.5000",
    exchange_rate_publication_date: "2026-12-18",
    quote_expires_at: now,
    checkout_url: null,
    terms_version: "phase5-demo",
    privacy_version: "phase5-demo",
    created_at: now,
    updated_at: now,
    completed_at: now,
  },
];

const realSummary = {
  checkout_allowed: true,
  balance_usd: 82.45,
  balance_exact_usd: "82.45000000",
  pending_usage_usd: 0.31,
  available_after_open_usage_usd: 82.14,
  available_exact_usd: "82.14000000",
  current_spending_rate_usd: 1.75,
  estimated_remaining_seconds: 168946,
  low_balance: false,
  low_balance_threshold_usd: 5,
  gpu_spending_30d_usd: 12.84,
  storage_spending_30d_usd: 0.52,
  usage_chart: [
    { date: "2026-12-14", purchases_usd: 50, gpu_usage_usd: 2.8, storage_usage_usd: 0.1, other_usd: 0 },
    { date: "2026-12-15", purchases_usd: 0, gpu_usage_usd: 4.2, storage_usage_usd: 0.2, other_usd: 0 },
    { date: "2026-12-16", purchases_usd: 100, gpu_usage_usd: 3.1, storage_usage_usd: 0.1, other_usd: 0 },
    { date: "2026-12-17", purchases_usd: 0, gpu_usage_usd: 2.74, storage_usage_usd: 0.12, other_usd: 0 },
    { date: "2026-12-18", purchases_usd: 0, gpu_usage_usd: 0, storage_usage_usd: 0, other_usd: 0 },
  ],
  transactions: [
    { id: "led-1", entry_type: "CREDIT_PURCHASE", amount_usd: 50, amount_exact: "50.00000000", balance_after_usd: 50, balance_after_exact: "50.00000000", reference_type: "payment_order", reference_id: "pay-synthetic-1", description: "Purchased USD service credits ($50.00)", created_at: now },
    { id: "led-2", entry_type: "GPU_USAGE", amount_usd: -12.84, amount_exact: "-12.84000000", balance_after_usd: 37.16, balance_after_exact: "37.16000000", reference_type: "usage_snapshot", reference_id: "usage-1", description: "Compute running usage for synthetic-demo", created_at: now },
    { id: "led-3", entry_type: "CREDIT_PURCHASE", amount_usd: 45.29, amount_exact: "45.29000000", balance_after_usd: 82.45, balance_after_exact: "82.45000000", reference_type: "payment_order", reference_id: "pay-synthetic-2", description: "Purchased USD service credits ($45.29)", created_at: now },
  ],
  payment_orders: orders,
  invoices,
  refunds: [
    { id: "ref-synthetic-1", payment_order_id: "pay-synthetic-1", amount: "12.50", currency: "RON", status: "PENDING", reason: "Synthetic partial refund confirmation", created_at: now, updated_at: now },
  ],
  disputes: [],
  billing_profiles: [roProfile, usProfile],
};

const billingSummary = {
  simulated: true,
  funding_mode: "REAL",
  notice: "Synthetic screenshot data",
  balance_usd: 0,
  available_after_open_usage_usd: 0,
  open_usage_usd: 0,
  current_spending_rate_usd: 1.75,
  current_spending_totals: { per_minute_usd: 0.02917, per_hour_usd: 1.75, per_24h_usd: 42, per_30d_usd: 1260 },
  billable_reservation_count: 1,
  estimated_remaining_seconds: 168946,
  estimated_remaining_hours: 46.93,
  additional_storage_rates: { per_gib_month_usd: 0.03, per_gib_30d_usd: 0.03, per_gib_720h_usd: 0.03, per_gib_24h_usd: 0.001, per_gib_hour_usd: 0.00004167, per_gib_minute_usd: 0.00000069, hours_per_month: 720, days_per_month: 30 },
  real: realSummary,
  transactions: [],
  usage: [
    { id: "usage-1", deployment_id: "dep-synthetic", deployment_name: "llm-demo", started_at: now, stopped_at: null, billable_seconds: 3700, gpu_seconds: 3700, gpu_count: 1, gpu_models: ["NVIDIA GeForce RTX 4090"], vcpus: 8, memory_mb: 24576, storage_gb: 40, cost_usd: 0.36, charge_kind: "COMPUTE_RUNNING", open: true, simulated: false },
  ],
};

const options = {
  payments_enabled: true,
  checkout_enabled: true,
  checkout_scope: "all_approved_accounts",
  provider: "revolut",
  api_version: "2025-12-04",
  funding_mode: "REAL",
  currency: "USD",
  minimum_credit_usd: "5.00",
  maximum_credit_usd: "10000.00",
  suggested_credit_usd: ["10.00", "25.00", "50.00", "100.00", "250.00", "500.00"],
  low_balance_threshold_usd: "5.00",
  terms_version: "phase5-demo-terms",
  privacy_version: "phase5-demo-privacy",
  invoicing_enabled: true,
  fiscal_review_pending: false,
  countries: [
    { code: "RO", name: "Romania" }, { code: "US", name: "United States" },
    { code: "GB", name: "United Kingdom" }, { code: "DE", name: "Germany" },
    { code: "FR", name: "France" },
  ],
  romanian_counties: ["Bistrița-Năsăud", "București", "Cluj", "Timiș"],
  country_rules: {
    default: {
      postal_required: true,
      region_required: false,
      region_label: "County / State / Province / Region",
      region_options: [],
    },
    by_country: {
      RO: {
        postal_required: true,
        region_required: true,
        region_label: "County / Bucharest",
        region_options: ["Bistrița-Năsăud", "București", "Cluj", "Timiș"],
      },
      US: {
        postal_required: true,
        region_required: true,
        region_label: "State / Province",
        region_options: ["California", "New York"],
      },
    },
    eu_countries: ["DE", "FR", "RO"],
    region_required_countries: ["RO", "US"],
    postal_optional_countries: [],
  },
  legal_company: { legal_name: "ZECE LA GRILE S.R.L.", tax_id: "53193948", trade_registry_number: "J2025100876005", registered_address: "Str. Împăratul Traian nr. 27, Bistrița", country_code: "RO" },
};

const financialOverview = {
  generated_at: now,
  revenue: {
    funds_collected_by_currency: { RON: { orders: 1, amount: "225.00", amount_minor: 22500 } },
    outstanding_customer_credits_usd: 82.45,
    outstanding_customer_credits_exact: "82.45000000",
    gpu_consumed_usd: 12.84,
    storage_consumed_usd: 0.52,
    refunds_usd: 0,
    chargebacks_usd: 0,
    payment_processing_fees: { available: false, reason: "Revolut fee statements are not yet ingested into the authoritative ledger" },
  },
  payment_statuses: [{ status: "COMPLETED", count: 1, amount_minor: 22500 }],
  orders: [{ ...orders[0], customer_email: user.email, customer_name: user.display_name }],
  pending_payments: [], failed_payments: [], refunds: [], disputes: [],
  webhooks: [{ provider_event_type: "ORDER_COMPLETED", provider_order_id: "rev-synthetic-1", merchant_reference: "CORESOME-SYNTHETIC-0001", outcome: "PROCESSED", failure_reason: null, duplicate_count: 0, received_at: now, processed_at: now }],
  payment_events: [{ order_id: "pay-synthetic-1", merchant_reference: "CORESOME-SYNTHETIC-0001", event_type: "order.completed", actor: "revolut_webhook", provider_event_type: "ORDER_COMPLETED", outcome: "success", detail: { verified_by: "server_to_server" }, created_at: now }],
  invoices: [{ ...invoices[0], customer_email: user.email, provider: "smartbill", company_key: "zlg-coresome", tax: "0.00", total: "225.00", attempt_count: 1, last_error: null }],
  customer_balances: [{ user_id: user.id, email: user.email, display_name: user.display_name, status: "APPROVED", balance_usd: 82.45, balance_exact: "82.45000000" }],
  adjustments: [],
  revenue_by_rig: { rig2: { gpu_rental_revenue_usd: 12.84, storage_revenue_usd: 0.52 } },
  revenue_by_gpu: [{ gpu_uuid: "GPU-SYNTHETIC-4090-01", host_id: "rig2", model: "NVIDIA GeForce RTX 4090", state: "RENTED", gpu_rental_revenue_usd: 12.84 }],
  exchange_rates: [{ publication_date: "2026-12-18", currency: "USD", rate: "4.5000", retrieved_at: now, sha256: "a".repeat(64) }],
  reconciliation: { ok: true, issues: [], completed_orders_missing_credit: [], completed_orders_missing_invoice: [], pending_webhooks: [], negative_wallets: [] },
  integration_health: { payments_enabled: true, checkout_enabled: true, revolut_api_version: "2025-12-04", revolut_secret_configured: true, revolut_webhook_secret_configured: true, invoicing_enabled: true, fiscal_gate_approved: true, invoice_series: "CORE" },
  gpu_utilization: { summary: { gpus_total: 1, gpus_available: 0, gpus_mining: 0, gpus_rented: 1 }, gpus: [{ gpu_uuid: "GPU-SYNTHETIC-4090-01", host_id: "rig2", model: "NVIDIA GeForce RTX 4090", state: "RENTED", utilization_percent: 72, utilization_quality: "measured", power_draw_w: 305, temperature_c: 67 }] },
};

const minimalAdminOverview = {
  infrastructure: { summary: {}, operations: {}, locations: [], hosts: [], gpus: [] },
  customers: [], instances: [], support: { unread_tickets: 0 },
  launch_state: { blockers: ["Synthetic screenshot data"] },
};

function contentFor(file) {
  const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml" };
  return types[path.extname(file)] || "application/octet-stream";
}

const server = http.createServer((request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  let candidate = path.join(dist, pathname === "/" ? "index.html" : pathname);
  if (!candidate.startsWith(dist) || !fs.existsSync(candidate) || fs.statSync(candidate).isDirectory()) {
    candidate = path.join(dist, "index.html");
  }
  response.writeHead(200, { "Content-Type": contentFor(candidate), "Cache-Control": "no-store" });
  fs.createReadStream(candidate).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = `http://127.0.0.1:${server.address().port}`;

const evidence = { phase: "5-billing-browser", synthetic_data_only: true, passed: false, checks: {}, screenshots: [], browser_events: [] };
const browser = await chromium.launch({ executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox", "--no-proxy-server"] });

async function setupPage(viewport) {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  page.on("console", (message) => { if (message.type() === "error") evidence.browser_events.push({ kind: "console", text: message.text() }); });
  page.on("pageerror", (error) => evidence.browser_events.push({ kind: "pageerror", text: String(error) }));
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const method = req.method();
    let payload;
    if (url.pathname === "/api/v1/auth/session") payload = { authenticated: true, user };
    else if (url.pathname === "/api/v1/account/notifications") payload = { unread_count: 0, items: [] };
    else if (url.pathname === "/api/v1/billing/summary") payload = billingSummary;
    else if (url.pathname === "/api/v1/billing/options") payload = options;
    else if (url.pathname === "/api/v1/billing/profiles") payload = { profiles: [roProfile, usProfile] };
    else if (url.pathname === "/api/v1/billing/quote" && method === "POST") {
      const body = req.postDataJSON();
      const ro = body.billing_profile?.country_code === "RO";
      payload = ro ? {
        requested_credit_usd: "50.00", checkout_currency: "RON", checkout_subtotal: "225.00", tax_amount: "0.00", checkout_total: "225.00",
        tax_treatment: "DEMO_ACCOUNTANT_APPROVED_POLICY", tax_rate_basis_points: 0, tax_inclusive: false, reverse_charge: false,
        exchange_rate: "4.5000", exchange_rate_publication_date: "2026-12-18", exchange_rate_source: "Banca Națională a României (official XML)",
        quote_expires_at: now, quote_token: "synthetic-signed-quote-token", country_code: "RO", account_type: body.billing_profile?.account_type ?? "BUSINESS",
      } : {
        requested_credit_usd: "50.00", checkout_currency: "USD", checkout_subtotal: "50.00", tax_amount: "0.00", checkout_total: "50.00",
        tax_treatment: "DEMO_ACCOUNTANT_APPROVED_POLICY", tax_rate_basis_points: 0, tax_inclusive: false, reverse_charge: false,
        exchange_rate: null, exchange_rate_publication_date: null, exchange_rate_source: null,
        quote_expires_at: now, quote_token: "synthetic-signed-quote-token", country_code: "US", account_type: body.billing_profile?.account_type ?? "BUSINESS",
      };
    } else if (url.pathname === "/api/v1/admin/overview") payload = minimalAdminOverview;
    else if (url.pathname === "/api/v1/admin/financial/overview") payload = financialOverview;
    else if (url.pathname === "/api/v1/admin/financial/balance-notifications") payload = {
      settings: {
        low_balance_threshold_usd: "5.00",
        early_warning_hours: 3,
        critical_warning_hours: 1,
      },
      active_usage_accounts: 0,
      states_by_level: {},
      sender: "Coresome Billing <billing@coresome.eu>",
    };
    else payload = {};
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(payload) });
  });
  return { context, page };
}

async function setTheme(page, wanted) {
  for (let i = 0; i < 5; i += 1) {
    if (await page.locator("html").getAttribute("data-theme") === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(80);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

async function capture(page, name) {
  await page.screenshot({ path: path.join(screenshotDir, name), fullPage: true, animations: "disabled" });
  evidence.screenshots.push(name);
}

try {
  const { context, page } = await setupPage({ width: 1440, height: 1000 });
  await page.goto(`${base}/dashboard/billing`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor({ timeout: 20_000 });
  await page.getByText("CORE-0001").first().waitFor();
  const themeToggle = page.locator("button.theme-toggle").first();
  assert.equal((await themeToggle.innerText()).trim(), "");
  assert.equal(await themeToggle.locator("svg").count(), 1);
  const initialTheme = await page.locator("html").getAttribute("data-theme");
  await themeToggle.click();
  const alternateTheme = await page.locator("html").getAttribute("data-theme");
  assert.notEqual(alternateTheme, initialTheme);
  assert.deepEqual(new Set([initialTheme, alternateTheme]), new Set(["dark", "light"]));
  await themeToggle.click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), initialTheme);
  const brandState = await page.evaluate(async () => {
    const link = document.querySelector("a.logo");
    const art = link?.querySelector(".brand-art");
    const src = art ? getComputedStyle(art).backgroundImage.match(/url\("([^"]+)"\)/)?.[1] : "";
    const image = new Image();
    image.src = src || "";
    let loaded = false;
    try { await image.decode(); loaded = image.naturalWidth > 0; } catch (_) {}
    return { label: link?.getAttribute("aria-label") || "", src, loaded };
  });
  assert.equal(brandState.label, "Coresome — European GPU Cloud");
  assert.match(brandState.src, /coresome-horizontal-dark-.*\.svg/);
  assert.equal(brandState.loaded, true);
  evidence.checks.theme_toggle_is_icon_only = true;
  evidence.checks.theme_has_only_light_and_dark = true;
  evidence.checks.coresome_eu_brand_artwork_loaded = true;
  evidence.checks.desktop_billing_rendered = true;
  evidence.checks.real_balance_visible = (await page.locator("body").innerText()).includes("$82.45");
  evidence.checks.invoice_history_visible = (await page.locator("body").innerText()).includes("CORE-0001");
  evidence.checks.usage_chart_visible = (await page.locator(".billing5-chart").count()) === 1;
  evidence.checks.refund_history_visible = (await page.locator("body").innerText()).includes("Synthetic partial refund confirmation");
  evidence.checks.active_charge_visible = (await page.locator("body").innerText()).includes("Active charges and retained storage");
  await page.locator("#billing-history-search").fill("CORE-0001");
  evidence.checks.billing_history_filter_works = (await page.locator("body").innerText()).includes("No matching activity");
  await page.getByRole("button", { name: "Clear filters", exact: true }).click();

  await setTheme(page, "light");
  await capture(page, "billing-wallet-light-1440.png");
  await setTheme(page, "dark");
  await capture(page, "billing-wallet-dark-1440.png");

  await page.getByRole("button", { name: "Add credits", exact: true }).click();
  await page.getByRole("heading", { name: "Add USD service credits", exact: true }).waitFor();
  await capture(page, "payment-add-credits-dark-1440.png");
  await page.locator(".modal .icon-button").click();
  await setTheme(page, "light");
  await page.getByRole("button", { name: "Add credits", exact: true }).click();
  await page.getByRole("heading", { name: "Add USD service credits", exact: true }).waitFor();
  await capture(page, "payment-add-credits-light-1440.png");
  await page.getByRole("button", { name: "$50 USD service credit", exact: true }).click();
  await page.getByRole("button", { name: /Continue/ }).click();
  await page.getByRole("heading", { name: "Billing details", exact: true }).waitFor();
  evidence.checks.romanian_county_searchable = await page.locator("#checkout-region").evaluate((el) => el.tagName === "INPUT" && el.getAttribute("list") === "checkout-region-options");
  await capture(page, "checkout-billing-profile-light-1440.png");
  await page.getByRole("button", { name: /Review final amount/ }).click();
  await page.getByRole("heading", { name: "Review and pay", exact: true }).waitFor();
  const romanianText = await page.locator(".modal").innerText();
  evidence.checks.romanian_quote_ron = /RON\s+225\.00/.test(romanianText) && romanianText.includes("4.5000");
  evidence.checks.terms_not_preselected = !(await page.locator('.billing5-legal-check input[type="checkbox"]').first().isChecked());
  await capture(page, "checkout-romanian-review-light-1440.png");

  await page.getByRole("button", { name: /Edit billing details/ }).click();
  await page.locator("#billing-saved-profile").selectOption("bp-us");
  await page.getByRole("button", { name: /Review final amount/ }).click();
  await page.getByRole("heading", { name: "Review and pay", exact: true }).waitFor();
  const usText = await page.locator(".modal").innerText();
  evidence.checks.international_quote_usd = usText.includes("50.00 USD");
  await capture(page, "checkout-international-review-light-1440.png");
  await page.locator(".modal .icon-button").click();

  await page.goto(`${base}/admin?tab=financial`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Financial administration", exact: true }).waitFor({ timeout: 20_000 });
  await page.getByText("Funds collected", { exact: true }).waitFor();
  evidence.checks.financial_admin_rendered = true;
  evidence.checks.fee_unavailable_disclosed = (await page.locator("body").innerText()).includes("Payment processing fees unavailable");
  const adminFinancialText = await page.locator("body").innerText();
  evidence.checks.webhook_delivery_visible = adminFinancialText.includes("Revolut webhook delivery") && adminFinancialText.includes("ORDER COMPLETED");
  evidence.checks.payment_lifecycle_audit_visible = adminFinancialText.includes("Payment lifecycle audit") && adminFinancialText.toLowerCase().includes("order completed");
  await setTheme(page, "light");
  await capture(page, "admin-financial-light-1440.png");
  await setTheme(page, "dark");
  await capture(page, "admin-financial-dark-1440.png");
  await context.close();

  const mobile = await setupPage({ width: 390, height: 844 });
  await mobile.page.goto(`${base}/dashboard/billing`, { waitUntil: "domcontentloaded" });
  await mobile.page.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor({ timeout: 20_000 });
  await setTheme(mobile.page, "light");
  await capture(mobile.page, "billing-wallet-mobile-light-390.png");
  await setTheme(mobile.page, "dark");
  await capture(mobile.page, "billing-wallet-mobile-dark-390.png");
  await mobile.page.getByRole("button", { name: "Add credits", exact: true }).click();
  await mobile.page.getByRole("heading", { name: "Add USD service credits", exact: true }).waitFor();
  evidence.checks.mobile_modal_no_overflow = await mobile.page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
  await capture(mobile.page, "payment-modal-mobile-390.png");
  await mobile.context.close();

  evidence.checks.zero_browser_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
} finally {
  await browser.close();
  server.close();
  fs.writeFileSync(evidencePath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence.browser_events));
console.log(JSON.stringify({ passed: true, checks: evidence.checks, screenshots: evidence.screenshots }));
