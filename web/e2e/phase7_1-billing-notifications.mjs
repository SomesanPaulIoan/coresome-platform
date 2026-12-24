import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const evidenceDir = path.join(repoRoot, "docs", "evidence", "phase7_1");
const screenshotDir = path.join(evidenceDir, "screenshots");
fs.mkdirSync(screenshotDir, { recursive: true });
const now = new Date().toISOString();

const forbidden = [
  "simulated balance",
  "simulated credit",
  "simulated funding",
  "simulated payment",
  "fiscal_review_pending",
  "fiscal review gate",
  "ro_individual_non_vat_owner_test",
  "owner test policy",
  "demo wallet",
  "mock payment",
];

const evidence = {
  phase: "7.1-billing-invoice-notifications-browser",
  mode: "generated-production-bundle-with-mocked-api",
  synthetic_ui_states_only: true,
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};

function scanBundle(directory) {
  if (!fs.existsSync(directory)) return 0;
  let count = 0;
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const full = path.join(directory, entry.name);
    if (entry.isDirectory()) count += scanBundle(full);
    else if (/\.(js|css|html)$/.test(entry.name)) {
      const text = fs.readFileSync(full, "utf8").toLowerCase();
      for (const term of forbidden) {
        assert.equal(text.includes(term), false, "bundle contains " + term);
      }
      count += 1;
    }
  }
  return count;
}

const customer = {
  id: "usr-owner-test",
  email: "owner@example.test",
  display_name: "Coresome Customer",
  role: "customer",
  status: "APPROVED",
  email_verified: true,
  can_deploy: true,
  theme_preference: "light",
  created_at: now,
  approved_at: now,
  last_login_at: now,
};

const invoiceAvailable = {
  id: "inv-core-0001",
  payment_order_id: "pay-1",
  status: "ISSUED",
  series: "CORE",
  number: "CORE-0001",
  currency: "RON",
  subtotal: "25.04",
  tax_amount: "0.00",
  total: "25.04",
  tax_treatment: "Supplier is not registered for VAT; no VAT charged",
  pdf_status: "AVAILABLE",
  pdf_preparing: false,
  issued_at: now,
  download_available: true,
  created_at: now,
};

const invoicePreparing = {
  ...invoiceAvailable,
  pdf_status: "PENDING",
  pdf_preparing: true,
  download_available: false,
};

const order = {
  id: "pay-1",
  merchant_reference: "CORESOME-PHASE71",
  status: "COMPLETED",
  provider_state: "COMPLETED",
  provider_order_id: "revolut-order-1",
  requested_credit_usd: "5.00",
  checkout_currency: "RON",
  checkout_subtotal: "25.04",
  tax_amount: "0.00",
  checkout_total: "25.04",
  tax_treatment: "Supplier is not registered for VAT; no VAT charged",
  exchange_rate: "5.0073",
  exchange_rate_publication_date: "2026-12-23",
  quote_expires_at: now,
  checkout_url: null,
  terms_version: "current",
  privacy_version: "current",
  created_at: now,
  updated_at: now,
  completed_at: now,
};

function billingSummary(invoice) {
  const real = {
    checkout_allowed: true,
    balance_usd: 5,
    balance_exact_usd: "5.00000000",
    promotional_balance_usd: 0,
    promotional_balance_exact_usd: "0.00000000",
    spendable_balance_usd: 5,
    spendable_balance_exact_usd: "5.00000000",
    pending_usage_usd: 0,
    available_after_open_usage_usd: 5,
    available_exact_usd: "5.00000000",
    paid_available_after_open_usage_usd: 5,
    current_spending_rate_usd: 0,
    estimated_remaining_seconds: null,
    low_balance: false,
    low_balance_threshold_usd: 5,
    gpu_spending_30d_usd: 0,
    storage_spending_30d_usd: 0,
    usage_chart: [],
    transactions: [
      {
        id: "ledger-1",
        entry_type: "CREDIT_PURCHASE",
        amount_usd: 5,
        amount_exact: "5.00000000",
        balance_after_usd: 5,
        balance_after_exact: "5.00000000",
        reference_type: "payment_order",
        reference_id: "pay-1",
        description: "Purchased USD service credits ($5.00)",
        created_at: now,
      },
    ],
    promotional_transactions: [],
    payment_orders: [order],
    invoices: [invoice],
    refunds: [],
    disputes: [],
    billing_profiles: [],
  };
  return {
    currency: "USD",
    notice: "Paid service credits and active promotional grants are available.",
    paid_balance_usd: 5,
    promotional_balance_usd: 0,
    balance_usd: 5,
    available_after_open_usage_usd: 5,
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
      per_gib_minute_usd: 0.00000069,
      hours_per_month: 720,
      days_per_month: 30,
    },
    real,
    usage: [],
  };
}

const options = {
  payments_enabled: true,
  checkout_enabled: true,
  checkout_scope: "all_approved_accounts",
  provider: "revolut",
  environment: "production",
  api_version: "2025-12-04",
  return_url: "https://coresome.eu/dashboard/billing?payment=return",
  cancel_url: "https://coresome.eu/dashboard/billing?payment=cancelled",
  webhook_url: "https://coresome.eu/api/v1/payments/revolut/webhook",
  currency: "USD",
  minimum_credit_usd: "5.00",
  maximum_credit_usd: "10000.00",
  suggested_credit_usd: ["5.00", "10.00", "25.00"],
  low_balance_threshold_usd: "5.00",
  terms_version: "current",
  privacy_version: "current",
  invoicing_enabled: true,
  countries: [{ code: "RO", name: "Romania" }],
  romanian_counties: ["Bistrița-Năsăud"],
  legal_company: {
    legal_name: "ZECE LA GRILE S.R.L.",
    tax_id: "53193948",
    trade_registry_number: "J2025100876005",
    registered_address: "Bistrița, România",
    country_code: "RO",
  },
};

const admin = {
  ...customer,
  id: "usr-admin",
  email: "admin@example.test",
  display_name: "Coresome Admin",
  role: "admin",
};

const minimalAdminOverview = {
  generated_at: now,
  infrastructure: {
    summary: { hosts_online: 4, hosts_total: 4 },
    standard_package: {
      hardware_qualified_gpus: 20,
      rentable_gpus: 20,
      currently_available_gpus: 19,
      capacity_shortfall: 0,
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
  templates: [],
  security_events: [],
  support: { total_tickets: 0, active_tickets: 0, unread_tickets: 0 },
  launch_state: { public_access: false, public_launch_blocked: true, blockers: [] },
};

const financialOverview = {
  generated_at: now,
  revenue: {
    funds_collected_by_currency: { RON: { orders: 1, amount: "25.04", amount_minor: 2504 } },
    outstanding_customer_credits_usd: 5,
    outstanding_customer_credits_exact: "5.00000000",
    gpu_consumed_usd: 0,
    storage_consumed_usd: 0,
    refunds_usd: 0,
    chargebacks_usd: 0,
    payment_processing_fees: { available: false, reason: "No fee statement imported" },
  },
  payment_statuses: [{ status: "COMPLETED", count: 1, amount_minor: 2504 }],
  orders: [{ ...order, customer_email: customer.email, customer_name: customer.display_name }],
  pending_payments: [],
  failed_payments: [],
  refunds: [],
  disputes: [],
  webhooks: [],
  payment_events: [],
  invoices: [
    {
      ...invoiceAvailable,
      customer_email: customer.email,
      provider: "smartbill",
      company_key: "zlg-coresome",
      tax: "0.00",
      attempt_count: 1,
      last_error: null,
      pdf_attempt_count: 1,
      pdf_last_error: null,
      email_delivery: {
        status: "SENT",
        attempt_count: 1,
        sent_at: now,
        accepted_by_smtp: true,
        delivery_confirmed: false,
      },
      email_delivery_count: 1,
      collection: {
        status: "RECORDED",
        provider_reference: "CARD:CORE-0001",
        attempt_count: 1,
        recorded_at: now,
        last_error: null,
      },
    },
  ],
  customer_balances: [
    {
      user_id: customer.id,
      email: customer.email,
      display_name: customer.display_name,
      status: "APPROVED",
      balance_usd: 5,
      balance_exact: "5.00000000",
      promotional_balance_usd: 0,
      promotional_balance_exact: "0.00000000",
      spendable_balance_usd: 5,
    },
  ],
  adjustments: [],
  revenue_by_rig: {},
  revenue_by_gpu: [],
  exchange_rates: [],
  reconciliation: {
    ok: true,
    issues: [],
    completed_orders_missing_credit: [],
    completed_orders_missing_invoice: [],
    pending_webhooks: [],
    negative_wallets: [],
  },
  integration_health: {
    payments_enabled: true,
    checkout_enabled: true,
    revolut_api_version: "2025-12-04",
    revolut_secret_configured: true,
    revolut_webhook_secret_configured: true,
    invoicing_enabled: true,
    invoice_series: "CORE",
  },
  gpu_utilization: {
    summary: { gpus_total: 20, gpus_available: 19, gpus_mining: 19, gpus_rented: 1 },
    gpus: [],
  },
};

const balanceSettings = {
  settings: {
    low_balance_threshold_usd: "5.00",
    early_warning_hours: 3,
    critical_warning_hours: 1,
  },
  active_usage_accounts: 0,
  states_by_level: {},
  sender: "Coresome Billing <billing@coresome.eu>",
};

function contentType(filename) {
  return (
    {
      ".html": "text/html; charset=utf-8",
      ".js": "text/javascript",
      ".css": "text/css",
      ".svg": "image/svg+xml",
      ".woff2": "font/woff2",
    }[path.extname(filename)] || "application/octet-stream"
  );
}

const server = http.createServer((request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  let candidate = path.join(dist, pathname === "/" ? "index.html" : pathname);
  if (!candidate.startsWith(dist) || !fs.existsSync(candidate) || fs.statSync(candidate).isDirectory()) {
    candidate = path.join(dist, "index.html");
  }
  response.writeHead(200, {
    "Content-Type": contentType(candidate),
    "Cache-Control": "no-store",
  });
  fs.createReadStream(candidate).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = "http://127.0.0.1:" + server.address().port;

async function mockApi(context, user, invoice) {
  const summary = billingSummary(invoice);
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const json = (body, status = 200) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(body),
      });
    if (pathname === "/api/v1/auth/session") {
      return json({ authenticated: true, user });
    }
    if (pathname === "/api/v1/account/notifications") {
      return json({ unread_count: 0, items: [] });
    }
    if (pathname === "/api/v1/dashboard") {
      return json({
        generated_at: now,
        summary: {
          account_status: "APPROVED",
          can_deploy: true,
          running_instances: 0,
          active_instances: 0,
          compute_active_instances: 0,
          stopped_workspaces: 0,
          reserved_gpus: 0,
          retained_storage_gb: 0,
          balance_usd: 5,
          open_usage_usd: 0,
          available_after_open_usage_usd: 5,
          current_spending_rate_usd: 0,
          estimated_remaining_seconds: null,
          paid_balance_usd: 5,
          promotional_balance_usd: 0,
          support_unread_count: 0,
        },
        recent_instances: [],
        recent_activity: [],
        notifications: [],
      });
    }
    if (pathname === "/api/v1/billing/summary") return json(summary);
    if (pathname === "/api/v1/billing/options") return json(options);
    if (pathname === "/api/v1/billing/profiles") return json({ profiles: [] });
    if (
      pathname === "/api/v1/billing/payments/pay-1/reconcile" &&
      request.method() === "POST"
    ) {
      return json(order);
    }
    if (pathname === "/api/v1/admin/overview") return json(minimalAdminOverview);
    if (pathname === "/api/v1/admin/financial/overview") {
      return json(financialOverview);
    }
    if (pathname === "/api/v1/admin/financial/balance-notifications") {
      return json(balanceSettings);
    }
    if (pathname === "/api/v1/admin/financial/fiscal-thresholds") {
      return json({
        period_key: "2026",
        owner_alert_recipient_configured: true,
        sender: "Coresome Billing <billing@coresome.eu>",
        policies: [],
      });
    }
    return json({});
  });
}

async function setTheme(page, theme) {
  for (let attempt = 0; attempt < 6; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === theme) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(60);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  evidence.bundle_files_scanned = scanBundle(dist);
  evidence.checks.generated_bundle_clean = evidence.bundle_files_scanned > 0;

  const readyContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await mockApi(readyContext, customer, invoiceAvailable);
  const readyPage = await readyContext.newPage();
  readyPage.on("pageerror", (error) => evidence.browser_events.push(String(error)));
  await readyPage.goto(base + "/dashboard/billing", { waitUntil: "domcontentloaded" });
  await readyPage.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor();
  const idleText = await readyPage.locator("body").innerText();
  assert.match(idleText, /\$5\.00/);
  assert.doesNotMatch(idleText, /running low|low service-credit|low usd/i);
  assert.equal(await readyPage.locator(".app-balance-pill.is-low").count(), 0);
  assert.equal(await readyPage.getByRole("button", { name: "Download PDF" }).isVisible(), true);
  assert.equal(await readyPage.getByRole("button", { name: "Resend invoice" }).isVisible(), true);
  await setTheme(readyPage, "light");
  await readyPage.screenshot({
    path: path.join(screenshotDir, "after-invoice-available-idle-light-desktop.png"),
    fullPage: true,
  });
  evidence.screenshots.push("after-invoice-available-idle-light-desktop.png");
  evidence.checks.idle_five_dollars_has_no_warning = true;
  evidence.checks.original_invoice_available = true;

  await setTheme(readyPage, "dark");
  await readyPage.setViewportSize({ width: 390, height: 844 });
  assert.equal(
    await readyPage.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
    false,
  );
  await readyPage.screenshot({
    path: path.join(screenshotDir, "after-invoice-available-idle-dark-mobile.png"),
    fullPage: true,
  });
  evidence.screenshots.push("after-invoice-available-idle-dark-mobile.png");
  evidence.checks.mobile_regression = true;
  await readyContext.close();

  const preparingContext = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await mockApi(preparingContext, customer, invoicePreparing);
  const preparingPage = await preparingContext.newPage();
  await preparingPage.goto(base + "/dashboard/billing", { waitUntil: "domcontentloaded" });
  await preparingPage.getByText("Your invoice is being prepared.", { exact: true }).waitFor();
  assert.equal(await preparingPage.getByRole("button", { name: "Download PDF" }).count(), 0);
  await setTheme(preparingPage, "dark");
  await preparingPage.screenshot({
    path: path.join(screenshotDir, "before-invoice-preparing-dark-desktop.png"),
    fullPage: true,
  });
  evidence.screenshots.push("before-invoice-preparing-dark-desktop.png");
  evidence.checks.invoice_preparing_state = true;
  await preparingContext.close();

  const returnContext = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await mockApi(returnContext, customer, invoiceAvailable);
  const returnPage = await returnContext.newPage();
  await returnPage.goto(base + "/dashboard/billing?payment=return&order=pay-1", {
    waitUntil: "domcontentloaded",
  });
  await returnPage
    .getByText("Payment successful! $5.00 has been added to your balance.", { exact: true })
    .waitFor();
  await returnPage.waitForFunction(() => window.location.search === "");
  await returnPage.getByRole("button", { name: "Dismiss notification" }).click();
  await returnPage.reload({ waitUntil: "domcontentloaded" });
  assert.equal(
    await returnPage
      .getByText("Payment successful! $5.00 has been added to your balance.", { exact: true })
      .count(),
    0,
  );
  evidence.checks.payment_success_authoritative_and_dismissed = true;
  await returnContext.close();

  const adminContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await mockApi(adminContext, admin, invoiceAvailable);
  const adminPage = await adminContext.newPage();
  await adminPage.goto(base + "/admin?tab=financial", { waitUntil: "domcontentloaded" });
  await adminPage.getByRole("heading", { name: "Invoice management", exact: true }).waitFor();
  const adminText = await adminPage.locator("body").innerText();
  assert.match(adminText, /PDF AVAILABLE/);
  assert.match(adminText, /Email SENT/);
  assert.match(adminText, /Collection RECORDED/);
  assert.match(adminText, /Usage-aware balance notifications/);
  await setTheme(adminPage, "light");
  await adminPage.screenshot({
    path: path.join(screenshotDir, "admin-invoice-delivery-light-desktop.png"),
    fullPage: true,
  });
  evidence.screenshots.push("admin-invoice-delivery-light-desktop.png");
  evidence.checks.admin_delivery_visibility = true;
  await adminContext.close();

  evidence.passed = true;
  fs.writeFileSync(
    path.join(evidenceDir, "browser-acceptance.json"),
    JSON.stringify(evidence, null, 2) + "\n",
  );
  console.log(JSON.stringify(evidence, null, 2));
} catch (error) {
  evidence.browser_events.push(String(error));
  fs.writeFileSync(
    path.join(evidenceDir, "browser-acceptance.json"),
    JSON.stringify(evidence, null, 2) + "\n",
  );
  throw error;
} finally {
  await browser.close();
  server.close();
}
