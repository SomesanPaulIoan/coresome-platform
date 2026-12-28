import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const evidenceDir = process.env.CORESOME_FINANCIAL_FIXTURE_DIR ?? path.join(repoRoot, "docs", "evidence", "phase9");
const screenshotDir = path.join(evidenceDir, "screenshots");
fs.mkdirSync(screenshotDir, { recursive: true });
const now = "2026-12-24T09:00:00Z";

const evidence = {
  phase: "9-commercial-activation-admin-browser",
  mode: "generated-production-bundle-with-mocked-api",
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  requests: [],
  browser_events: [],
};
const requests = [];

const user = {
  id: "usr-admin",
  email: "admin@example.test",
  display_name: "Coresome Admin",
  role: "admin",
  status: "APPROVED",
  email_verified: true,
  can_deploy: true,
  theme_preference: "light",
  created_at: now,
  approved_at: now,
  last_login_at: now,
  admin_origin: null,
};

const adminOverview = {
  generated_at: now,
  infrastructure: {
    summary: { hosts_online: 4, hosts_total: 4 },
    standard_package: {
      hardware_qualified_gpus: 20,
      rentable_gpus: 20,
      currently_available_gpus: 20,
      capacity_shortfall: 0,
    },
    operations: {},
    locations: [], hosts: [], gpus: [], standard_capacity: [], model_cache: [],
  },
  customers: [], instances: [], pricing: [], templates: [], security_events: [],
  support: { total_tickets: 0, active_tickets: 0, unread_tickets: 0 },
  launch_state: { public_access: false, public_launch_blocked: true, blockers: [] },
};

const invoice = {
  id: "inv-core-0001",
  payment_order_id: "pay-1",
  customer_email: "owner@example.test",
  series: "CORE",
  number: "CORE-0001",
  status: "ISSUED",
  currency: "RON",
  total: "25.04",
  tax: "0.00",
  attempt_count: 1,
  last_error: null,
  pdf_status: "AVAILABLE",
  pdf_attempt_count: 1,
  pdf_last_error: null,
  email_delivery: { status: "SENT", attempt_count: 1, sent_at: now, accepted_by_smtp: true, delivery_confirmed: false },
  email_delivery_count: 1,
  collection: { status: "RECORDED", provider_reference: "CARD:CORE-0001", attempt_count: 1, recorded_at: now, last_error: null },
  efactura_status: "REVIEW_REQUIRED",
  efactura_note: "Manual SmartBill/SPV review pending.",
  efactura_evidence_ref: "docs/PHASE_9_COMMERCIAL_ACTIVATION_REPORT.md",
  efactura_updated_by: "phase9-release",
  efactura_updated_at: now,
  created_at: now,
  issued_at: now,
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
  orders: [], pending_payments: [], failed_payments: [], refunds: [], disputes: [],
  webhooks: [], payment_events: [], invoices: [invoice], customer_balances: [],
  adjustments: [], revenue_by_rig: {}, revenue_by_gpu: [], exchange_rates: [],
  reconciliation: { ok: true, issues: [], completed_orders_missing_credit: [], completed_orders_missing_invoice: [], pending_webhooks: [], negative_wallets: [] },
  integration_health: {
    payments_enabled: true, checkout_enabled: true, revolut_api_version: "2025-12-04",
    revolut_secret_configured: true, revolut_webhook_secret_configured: true,
    invoicing_enabled: true, fiscal_gate_approved: true, invoice_series: "CORE",
  },
  gpu_utilization: { summary: { gpus_total: 20, gpus_available: 20, gpus_mining: 20, gpus_rented: 0 }, gpus: [] },
};

const balanceSettings = {
  settings: { low_balance_threshold_usd: "5.00", early_warning_hours: 3, critical_warning_hours: 1 },
  active_usage_accounts: 0,
  states_by_level: {},
  sender: "Coresome Billing <billing@coresome.eu>",
};

const checkoutPolicies = {
  policies: [
    {
      id: "approved-ro-individual-no-v2",
      version: 2,
      country_code: "RO",
      customer_type: "INDIVIDUAL",
      vat_registered: "NO",
      treatment: "RO_SMALL_BUSINESS_NON_VAT_INDIVIDUAL",
      tax_rate_percent: "0.00",
      tax_inclusive: false,
      reverse_charge: false,
      vies_required: false,
      invoice_note: "Supplier is not registered for standard Romanian VAT; no VAT charged.",
      reporting_note: "Monitor Romanian small-business threshold and reporting obligations.",
      smartbill_tax_name: "",
      revolut_currency_ready: true,
      smartbill_currency_ready: true,
      status: "APPROVED",
      approved_by: "phase9-owner-approved-release",
      approved_at: now,
      evidence_ref: "docs/PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-24.md",
    },
  ],
  checkout_contexts: [{ country_code: "RO", account_type: "INDIVIDUAL", vat_registered: "NO" }],
};
checkoutPolicies.groups = [
  {
    id: "RO_INDIVIDUAL", name: "Romanian Individual", region_scope: "RO",
    customer_type: "INDIVIDUAL", vat_registered: "NO", checkout_currency: "RON",
    status: "ACTIVE", prerequisite_code: "", prerequisite_detail: "",
    evidence_ref: "docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md",
    policies: checkoutPolicies.policies,
  },
  {
    id: "EU_BUSINESS", name: "EU Business", region_scope: "EU",
    customer_type: "BUSINESS", vat_registered: "ANY", checkout_currency: "USD",
    status: "ACTIVE_LIMITED", prerequisite_code: "SELLER_INTRA_EU_VAT_ID_FOR_REVERSE_CHARGE",
    prerequisite_detail: "Reverse charge activates after the seller intra-EU VAT registration is recorded.",
    evidence_ref: "docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md", policies: [],
  },
];

let fiscalThresholds = {
  period_key: "2026",
  owner_alert_recipient_configured: true,
  sender: "Coresome Billing <billing@coresome.eu>",
  policies: [
    {
      id: "eu-tbe-b2c-10000-eur", version: 1,
      name: "EU cross-border B2C services threshold",
      scope_type: "EU_B2C_TBE", scope_value: "",
      threshold_amount_minor: 1000000, threshold_amount: "10000.00 EUR", threshold_currency: "EUR",
      current_external_turnover: "0.00 EUR", measurement_complete: true,
      warning_percentages: [70, 85, 95, 100], enabled: true,
      legal_basis: "VAT Directive Article 59a and ANAF Form 085 guidance.",
      resolution_requirement: "Register for Union OSS or obtain a written accountant decision before exceeding the threshold.",
      evidence_ref: "docs/PHASE_7_3_INTERNATIONAL_ACTIVATION_MATRIX.md",
      state: {
        measured_by_currency: { USD: { amount_minor: 900000, amount: "9000.00" } },
        measured_amount: "9000.00", converted_amount: "8653.85 EUR",
        projected_period_end_amount: "13250.00 EUR", utilization_percent: "86.54",
        highest_crossed_band: 85, last_notified_band: 85,
        conversion: {}, conversion_rate_date: "2026-12-23",
        conversion_source: "https://curs.bnr.ro/nbrfxrates.xml", conversion_response_sha256: "a".repeat(64),
        last_evaluated_at: 1798101500, last_error: null,
      },
    },
    {
      id: "ro-small-business-platform-turnover", version: 1,
      name: "Romanian small-business VAT threshold — Coresome platform turnover",
      scope_type: "RO_PLATFORM_TURNOVER", scope_value: "",
      threshold_amount_minor: null, threshold_amount: "Not configured", threshold_currency: "RON",
      current_external_turnover: "Not entered", measurement_complete: false,
      warning_percentages: [70, 85, 95, 100], enabled: false,
      legal_basis: "Current statutory threshold and other-company revenue scope require accountant confirmation.",
      resolution_requirement: "Enter the accountant-confirmed current RON threshold and scope before enabling this alert.",
      evidence_ref: "docs/PHASE_7_3_INTERNATIONAL_ACTIVATION_MATRIX.md",
      state: {
        measured_by_currency: {}, measured_amount: "0.00", converted_amount: null,
        projected_period_end_amount: null, utilization_percent: null,
        highest_crossed_band: null, last_notified_band: null, conversion: {},
        conversion_rate_date: null, conversion_source: null, conversion_response_sha256: null,
        last_evaluated_at: 1798101500, last_error: null,
      },
    },
  ],
};

const contentType = (filename) => ({
  ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
  ".svg": "image/svg+xml", ".woff2": "font/woff2",
}[path.extname(filename)] || "application/octet-stream");

const server = http.createServer((request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  let candidate = path.join(dist, pathname === "/" ? "index.html" : pathname);
  if (!candidate.startsWith(dist) || !fs.existsSync(candidate) || fs.statSync(candidate).isDirectory()) {
    candidate = path.join(dist, "index.html");
  }
  response.writeHead(200, { "Content-Type": contentType(candidate), "Cache-Control": "no-store" });
  fs.createReadStream(candidate).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = `http://127.0.0.1:${server.address().port}`;

async function mockApi(context) {
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const method = request.method();
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname === "/api/v1/auth/session") return json({ authenticated: true, user });
    if (pathname === "/api/v1/admin/overview") return json(adminOverview);
    if (pathname === "/api/v1/admin/financial/overview") return json(financialOverview);
    if (pathname === "/api/v1/admin/financial/balance-notifications") return json(balanceSettings);
    if (pathname === "/api/v1/admin/financial/checkout-policies") return json(checkoutPolicies);
    if (pathname === "/api/v1/admin/financial/fiscal-thresholds" && method === "GET") return json(fiscalThresholds);
    if (pathname.startsWith("/api/v1/admin/financial/fiscal-thresholds/") && method === "PUT") {
      const body = request.postDataJSON();
      requests.push({ path: pathname, method, body });
      const id = decodeURIComponent(pathname.split("/").pop());
      fiscalThresholds = {
        ...fiscalThresholds,
        policies: fiscalThresholds.policies.map((item) => item.id === id
          ? { ...item, version: item.version + 1, warning_percentages: body.warning_percentages, threshold_amount_minor: Math.round(Number(body.threshold_amount) * 100), threshold_amount: `${Number(body.threshold_amount).toFixed(2)} ${body.threshold_currency}`, threshold_currency: body.threshold_currency, enabled: body.enabled, evidence_ref: body.evidence_ref }
          : item),
      };
      return json(fiscalThresholds);
    }
    if (pathname === "/api/v1/admin/financial/invoices/inv-core-0001/efactura" && method === "PUT") {
      const body = request.postDataJSON();
      requests.push({ path: pathname, method, body });
      financialOverview.invoices[0] = { ...financialOverview.invoices[0], efactura_status: body.status, efactura_note: body.note, efactura_evidence_ref: body.evidence_ref };
      return json(financialOverview.invoices[0]);
    }
    if (pathname === "/api/v1/account/notifications") return json({ unread_count: 0, items: [] });
    return json({});
  });
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 6; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(60);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await mockApi(context);
  const page = await context.newPage();
  page.on("console", (message) => { if (message.type() === "error") evidence.browser_events.push(message.text().slice(0, 300)); });
  page.on("pageerror", (error) => evidence.browser_events.push(String(error).slice(0, 300)));
  page.on("response", (response) => { if (response.status() >= 400) evidence.browser_events.push(`${response.status()} ${new URL(response.url()).pathname}`); });

  await page.goto(`${base}/admin?tab=financial`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Fiscal threshold monitoring", exact: true }).waitFor();
  await page.getByRole("heading", { name: "Commercial fiscal groups", exact: true }).waitFor();
  const pageText = await page.locator("body").innerText();
  assert.match(pageText, /EU cross-border B2C services threshold/);
  assert.match(pageText, /86\.54% of threshold/);
  assert.match(pageText, /85% band crossed/i);
  assert.match(pageText, /e-Factura REVIEW_REQUIRED/);
  assert.match(pageText, /RO_SMALL_BUSINESS_NON_VAT_INDIVIDUAL/);
  assert.match(pageText, /Reverse charge activates after the seller intra-EU VAT registration/);
  assert.doesNotMatch(pageText, /owner-authorized restricted test/i);
  evidence.checks.threshold_monitoring_and_romanian_policy_visible = true;

  await page.getByRole("button", { name: "Add policy override", exact: true }).click();
  const policyDialog = page.getByRole("dialog");
  await policyDialog.getByRole("heading", { name: "Add an exact-country policy override", exact: true }).waitFor();
  assert.equal(await policyDialog.getByRole("checkbox", { name: /I confirm the owner\/accountant approved/ }).count(), 0);
  assert.equal(await policyDialog.getByRole("checkbox", { name: /Require live VIES validation/ }).count(), 1);
  await policyDialog.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  evidence.checks.policy_activation_has_no_redundant_confirmation = true;

  const euRow = page.locator("tr").filter({ hasText: "EU cross-border B2C services threshold" });
  await euRow.getByRole("button", { name: "Configure" }).click();
  const thresholdDialog = page.getByRole("dialog");
  await thresholdDialog.getByRole("heading", { name: "Configure fiscal threshold monitoring", exact: true }).waitFor();
  await thresholdDialog.getByLabel(/Warning bands/).fill("60,80,90,100");
  await thresholdDialog.getByRole("checkbox", { name: /Enable proactive alert/ }).check();
  await thresholdDialog.getByRole("checkbox", { name: /I confirm the amount/ }).check();
  await thresholdDialog.getByRole("button", { name: "Save threshold monitoring" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  const thresholdRequest = requests.find((item) => item.path.includes("fiscal-thresholds/"));
  assert.deepEqual(thresholdRequest.body.warning_percentages, [60, 80, 90, 100]);
  assert.equal(thresholdRequest.body.enabled, true);
  assert.match(thresholdRequest.body.evidence_ref, /PHASE_7_3_INTERNATIONAL/);
  evidence.checks.threshold_configuration_ui_saves_audited_fields = true;

  await page.getByRole("button", { name: "e-Factura", exact: true }).click();
  const eDialog = page.getByRole("dialog");
  await eDialog.getByRole("heading", { name: "Record verified e-Factura status", exact: true }).waitFor();
  await eDialog.getByLabel("Verified status").selectOption("ACCEPTED");
  await eDialog.getByLabel("Verification note").fill("SPV acceptance receipt checked manually by the authorised owner.");
  await eDialog.getByLabel("Evidence reference").fill("spv-manual-receipt-2026-12-24-0001");
  await eDialog.getByRole("checkbox", { name: /I verified this e-Factura state/ }).check();
  await eDialog.getByRole("button", { name: "Record verified status" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  const eRequest = requests.find((item) => item.path.endsWith("/efactura"));
  assert.equal(eRequest.body.status, "ACCEPTED");
  assert.match(eRequest.body.evidence_ref, /spv-manual-receipt/);
  evidence.checks.efactura_manual_evidence_ui = true;

  // The earlier screens remain unchanged. Exercise only synthetic wallets on the local origin.
  financialOverview.customer_balances = ["A", "B"].map(letter => ({
    user_id: "fixture-" + letter, display_name: "Operator fixture " + letter,
    email: letter + "@example.test", status: "APPROVED", balance_exact: "0.00000000",
    promotional_balance_exact: "0.00000000", spendable_balance_usd: 0,
  }));
  const posted = [];
  await page.route("**/api/v1/admin/financial/accounts/*/adjust", async route => {
    const req = route.request();
    assert.equal(new URL(req.url()).origin, base);
    assert.equal(req.method(), "POST");
    const wallet = new URL(req.url()).pathname.split("/").at(-2);
    const key = req.headers()["idempotency-key"];
    const body = req.postDataJSON();
    assert(key && body.confirm_adjustment && body.amount_usd === "3.00");
    posted.push({key, body, wallet});
    // Simulate a committed change whose response is unreadable, followed by a replay receipt.
    if (posted.length === 1) return route.fulfill({status:200,body:""});
    const created = posted.length === 3;
    return route.fulfill({json:{entry_id:"led-fixture-" + wallet,created,balance_usd:"3.00000000"}});
  });
  await page.reload();
  const wallet = letter => page.getByRole("row").filter({hasText:"Operator fixture "+letter});
  await wallet("A").getByRole("button",{name:"Adjust"}).click();
  const modal = page.getByRole("dialog");
  const amount = modal.locator("#admin-adjust-amount");
  const reason = modal.locator("#admin-adjust-reason");
  const approval = modal.getByRole("checkbox");
  const apply = modal.getByRole("button",{name:"Apply adjustment"});
  await reason.fill("Synthetic adjustment");
  for (const invalid of ["3,00","0","0.000000001","3x00"]) {
    await amount.fill(invalid);
    await approval.check();
    assert(await apply.isDisabled());
  }
  await amount.fill("3.00");
  assert(!await approval.isChecked());
  await approval.check();
  await apply.click();
  await modal.getByRole("alert").waitFor();
  assert(await amount.isDisabled());
  await modal.getByRole("button",{name:"Cancel"}).click();
  await wallet("A").getByRole("button",{name:"Review pending"}).click();
  assert(!await approval.isChecked());
  await approval.check();
  await modal.getByRole("button",{name:"Retry same adjustment"}).click();
  await page.getByText(/Already posted, no duplicate/).waitFor();
  assert.deepEqual(posted[0],posted[1]);
  await page.setViewportSize({width:390,height:844});
  await wallet("B").getByRole("button",{name:"Adjust"}).click();
  assert(!await approval.isChecked() && !(await amount.inputValue()) && !(await reason.inputValue()));
  await amount.fill("3.00");
  await reason.fill("Second fixture");
  await approval.check();
  await apply.click();
  await page.getByText(/Adjustment posted.*led-fixture-fixture-B/).waitFor();
  assert.equal(posted.length,3);
  assert.notEqual(posted[1].key,posted[2].key);
  assert.equal(posted[2].wallet,"fixture-B");
  assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1));
  evidence.checks.adjustment_receipts_retry_and_account_reset = true;
  await page.setViewportSize({width:1440,height:1000});

  await setTheme(page, "light");
  await page.screenshot({ path: path.join(screenshotDir, "admin-commercial-activation-light-desktop.png"), fullPage: true });
  evidence.screenshots.push("admin-commercial-activation-light-desktop.png");
  await setTheme(page, "dark");
  await page.screenshot({ path: path.join(screenshotDir, "admin-commercial-activation-dark-desktop.png"), fullPage: true });
  evidence.screenshots.push("admin-commercial-activation-dark-desktop.png");
  evidence.checks.desktop_light_and_dark = true;
  assert.equal(evidence.browser_events.length, 0, JSON.stringify(evidence.browser_events));
  evidence.checks.no_browser_errors = true;
  evidence.passed = true;

  await context.close();
  evidence.requests = requests.map((item) => ({ path: item.path, method: item.method }));
  fs.writeFileSync(path.join(evidenceDir, "browser-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  console.log(JSON.stringify({ passed: true, checks: Object.keys(evidence.checks).length, screenshots: evidence.screenshots.length }, null, 2));
} catch (error) {
  evidence.browser_events.push(String(error));
  fs.writeFileSync(path.join(evidenceDir, "browser-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  throw error;
} finally {
  await browser.close();
  server.close();
}
