import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_FOUNDER_UI_URL ?? "http://127.0.0.1:4174").replace(/\/$/, "");
const outputPath = path.join(repoRoot, "docs", "evidence", "founder-notifications", "browser-acceptance.json");
const screenshotDir = path.join(repoRoot, "docs", "evidence", "founder-notifications", "screenshots");
const now = new Date().toISOString();

const definitions = [
  ["customer_registration", "New customer registration", false],
  ["invitation_redemption", "Founding Beta redemption", false],
  ["first_instance_ready", "First GPU instance ready", false],
  ["instance_launch", "Every instance launch", false],
  ["instance_termination", "Instance termination", false],
  ["real_payment", "Successful real credit purchase", true],
  ["refunds", "Confirmed refunds", true],
  ["disputes", "Disputes and chargebacks", true],
  ["invoice_issuance_failure", "Invoice issuance failure", true],
  ["invoice_pdf_failure", "Invoice PDF retrieval failure", true],
  ["invoice_email_failure", "Customer invoice email failure", true],
  ["credit_exhausted", "Customer credit exhausted", true],
  ["instance_failure", "Confirmed instance failure", true],
];

let settings = {
  enabled: true,
  recipient_email: "paul.somesan02@gmail.com",
  categories: Object.fromEntries(definitions.map(([id, , critical]) => [id, { enabled: !["credit_exhausted", "instance_failure"].includes(id), delivery_mode: "immediate" }])),
  digest_enabled: true,
  digest_time: "09:00",
  digest_timezone: "Europe/Bucharest",
  sender_identity: "alerts",
  sender_address: "alerts@coresome.eu",
  version: 1,
  updated_at: null,
  updated_by: null,
};

let history = [
  {
    id: "fev-sent-1", event_type: "payment.completed", category: "real_payment",
    recipient_email: "paul.somesan02@gmail.com", occurred_at: now,
    subject: "[Coresome] New paying customer — $10.00", delivery_mode: "immediate",
    status: "SENT", failure_class: "NONE", attempt_count: 1, retried: false,
    last_error: null, next_attempt_at: null, message_id: "<sent@coresome.eu>",
    sent_at: now, test: false, title: "Verified Revolut payment", summary: "Paid purchase recorded.", details: [], note: "",
  },
  {
    id: "fev-failed-1", event_type: "customer.registration", category: "customer_registration",
    recipient_email: "paul.somesan02@gmail.com", occurred_at: now,
    subject: "[Coresome] New customer registration — Sample", delivery_mode: "immediate",
    status: "FAILED", failure_class: "TRANSIENT", attempt_count: 2, retried: true,
    last_error: "SMTP_DISCONNECTED: temporary network failure", next_attempt_at: now,
    message_id: null, sent_at: null, test: false, title: "Sample registered", summary: "Registration recorded.", details: [], note: "",
  },
  {
    id: "fev-pending-1", event_type: "founder.test", category: "test",
    recipient_email: "paul.somesan02@gmail.com", occurred_at: now,
    subject: "[Coresome][TEST] Founder notification — delivery verification", delivery_mode: "immediate",
    status: "PENDING_CREDENTIALS", failure_class: "NONE", attempt_count: 0, retried: false,
    last_error: null, next_attempt_at: null, message_id: null, sent_at: null,
    test: true, title: "Controlled test", summary: "Test only.", details: [], note: "",
  },
];

const templates = [
  ...definitions.map(([id, label, critical]) => ({
    category: id, label, description: `${label} activity`, critical,
    default_enabled: !["credit_exhausted", "instance_failure"].includes(id),
    subject: id === "real_payment" ? "[Coresome] New paying customer — $10.00" : `[Coresome] ${label}`,
    text: `Coresome founder notification\n\n${label}\n\nEvent details:\n- Customer: Sample Customer\n- Recorded: ${now}`,
    html: `<!doctype html><html><body><h1>Coresome</h1><h2>${label}</h2><p>Sample branded email preview.</p></body></html>`,
    rows: [["Customer", "Sample Customer"]],
  })),
  {
    category: "daily_digest", label: "Daily founder digest", description: "Daily business report",
    critical: false, default_enabled: true, subject: "[Coresome] Daily business digest — 24 Dec 2026",
    text: "Daily business digest\n\nCash receipts are separate from purchased, consumed, promotional and administrative credits.",
    html: "<!doctype html><html><body><h1>Coresome</h1><h2>Daily business digest</h2></body></html>",
    rows: [["Report period", "2026-12-24"]],
  },
];

function founderOverview() {
  return {
    generated_at: now,
    settings,
    definitions: definitions.map(([id, label, critical]) => ({
      id, label, description: `${label} activity`, critical,
      default_enabled: !["credit_exhausted", "instance_failure"].includes(id),
    })),
    delivery: {
      sender_address: "alerts@coresome.eu",
      mode: "rig2_monitor_relay",
      sender_ready: true,
      pending: history.filter((item) => ["PENDING", "QUEUED", "PENDING_CREDENTIALS", "DIGEST_PENDING"].includes(item.status)).length,
      sent: history.filter((item) => item.status === "SENT").length,
      failed: history.filter((item) => item.status.startsWith("FAILED")).length,
      retried: history.filter((item) => item.retried).length,
      suppressed: 0,
    },
    founding_beta: {
      invitations_generated: 120,
      invitations_redeemed: 44,
      invitations_unused: 68,
      invitations_expired: 6,
      invitations_revoked: 2,
      registered_beta_customers: 43,
      promotional_credit_granted_usd: "$440.00",
      promotional_credit_consumed_usd: "$126.50",
      customers_launched: 21,
      customers_purchased: 7,
      invitation_to_registration_conversion_percent: 35.8,
      registration_to_first_instance_conversion_percent: 48.8,
      beta_to_paid_conversion_percent: 16.3,
    },
    history,
    templates,
  };
}

const requests = [];
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

const evidence = {
  suite: "founder-notifications-browser",
  mode: "generated-production-bundle-with-mocked-api",
  checked_at: now,
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};

try {
  fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, colorScheme: "dark" });
  const page = await context.newPage();
  page.on("pageerror", (error) => evidence.browser_events.push(String(error).slice(0, 300)));
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname === "/api/v1/auth/session") return json({
      authenticated: true,
      user: { id: "usr-admin", email: "owner@coresome.test", display_name: "Owner", role: "admin", status: "APPROVED", email_verified: true, can_deploy: true, mfa_enabled: true, theme_preference: "dark", created_at: now, last_login_at: now },
    });
    if (pathname === "/api/v1/account/notifications") return json({ unread_count: 0, items: [] });
    if (pathname === "/api/v1/account/preferences") return json({ ok: true });
    if (pathname === "/api/v1/admin/mfa") return json({ email: "owner@coresome.test", enabled: true, enrolled_at: now, enrollment_pending: false, recovery_codes_remaining: 10 });
    if (pathname === "/api/v1/admin/notifications" && request.method() === "GET") return json({
      settings: { version: 1, enabled: true, recipient: "paul.somesan02@gmail.com", minimum_severity: "warning", grouping_window_s: 0, reminder_interval_s: 300, admin_url: "https://coresome.eu/admin?tab=notifications", thresholds: { gpu_temperature_c: 85, storage_free_bytes: 1073741824, api_error_rate_percent: 5, api_latency_ms: 2000, workload_failure_rate_percent: 5 }, categories: {}, maintenance_windows: [] },
      recipient: "paul.somesan02@gmail.com", recipient_fixed: true, category_definitions: {},
      delivery: { operational: true, status: "delivery_verified", configured: true, credentials_pending: false, ready: true, smtp_security: "SSL", sender_address: "alerts@coresome.eu", pending_queue: 0, failed_24h: 0 },
      control: { available: true, error: null, synced: true, sync_error: null, settings_version: 1, synced_version: 1 },
      monitor: null, alert_state: null, test_requests: [], updated_at: now,
    });
    if (pathname === "/api/v1/admin/email/status") return json({ enabled: true, provider: "purelymail", configured: true, credentials_pending: false, identities: {}, outbox: { transactional: {}, billing: {} }, failed_messages: [], events: [], mailboxes: {}, test_recipient: "paul.somesan02@gmail.com", last_success_at: now });
    if (pathname === "/api/v1/admin/overview") return json({ infrastructure: { summary: { hosts_online: 4, hosts_total: 4 }, standard_package: { currently_available_gpus: 17, rentable_gpus: 20, capacity_shortfall: 0 }, operations: {}, locations: [], hosts: [], gpus: [], standard_capacity: [], model_cache: [] }, customers: [], instances: [], pricing: [], standard_package_policy: { vcpus_per_gpu: 8, ram_ratio_to_nominal_vram: 1, included_storage_gib_per_gpu: 20, additional_storage_gib_month_usd: 0.03, policy_version: 1, updated_at: now }, templates: [], security_events: [], support: { total_tickets: 0, active_tickets: 0, unread_tickets: 0 }, launch_state: { public_access: false, public_launch_blocked: true, blockers: ["independent review"] } });
    if (pathname === "/api/v1/admin/founder-notifications" && request.method() === "GET") return json(founderOverview());
    if (pathname === "/api/v1/admin/founder-notifications" && request.method() === "PUT") {
      const body = request.postDataJSON();
      requests.push({ path: pathname, body });
      settings = { ...settings, ...body, version: settings.version + 1, updated_at: now, updated_by: "usr-admin" };
      return json(founderOverview());
    }
    if (pathname === "/api/v1/admin/founder-notifications/test" && request.method() === "POST") {
      const body = request.postDataJSON();
      requests.push({ path: pathname, body });
      history = [{ ...history[2], id: `fev-test-${history.length}`, occurred_at: now, status: "QUEUED", category: body.category, subject: `[Coresome][TEST] Founder notification — ${body.category}` }, ...history];
      return json({ queued: true, test: true, notice: "Clearly labelled test notification queued. It contains no customer or financial transaction data." }, 202);
    }
    if (pathname.startsWith("/api/v1/admin/founder-notifications/") && pathname.endsWith("/retry")) {
      const eventId = pathname.split("/")[6];
      requests.push({ path: pathname, body: request.postDataJSON() });
      history = history.map((item) => item.id === eventId ? { ...item, status: "QUEUED", failure_class: "NONE", last_error: null } : item);
      return json({ id: eventId, status: "QUEUED" });
    }
    return json({});
  });

  await page.goto(`${base}/admin?tab=notifications`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.getByRole("heading", { name: "Founder notifications", exact: true }).waitFor();
  await page.getByText("Rig 2 alerts relay", { exact: true }).waitFor();
  const body = await page.locator("body").innerText();
  assert.match(body, /alerts@coresome\.eu/);
  assert.match(body, /Rig 2 alerts relay/i);
  assert.match(body, /paul\.somesan02@gmail\.com/);
  assert.match(body, /Founding Beta summary/);
  assert.match(body, /\$440\.00/);
  evidence.checks.founder_panel_and_relay_sender_visible = true;

  await page.getByLabel("Founder recipient").fill("founder.test@example.test");
  await page.getByLabel("Enable New customer registration").uncheck();
  await page.getByLabel("Founding Beta redemption delivery").selectOption("digest");
  await page.getByLabel("Digest time", { exact: true }).fill("08:30");
  await page.getByRole("button", { name: "Save founder settings" }).click();
  await page.getByText("Founder notification preferences saved.").waitFor();
  const save = requests.find((item) => item.path === "/api/v1/admin/founder-notifications");
  assert.equal(save.body.recipient_email, "founder.test@example.test");
  assert.equal(save.body.categories.customer_registration.enabled, false);
  assert.equal(save.body.categories.invitation_redemption.delivery_mode, "digest");
  assert.equal(save.body.digest_time, "08:30");
  evidence.checks.independent_category_recipient_and_digest_configuration = true;

  await page.getByLabel("Preview template").selectOption("real_payment");
  assert.match(await page.locator(".founder-template-preview").innerText(), /New paying customer/);
  await page.getByTitle("Branded email preview: Successful real credit purchase").waitFor();
  evidence.checks.template_preview = true;

  await page.getByLabel("Test template").selectOption("customer_registration");
  await page.getByRole("button", { name: "Send labelled test" }).click();
  await page.getByText(/Clearly labelled test notification queued/).waitFor();
  const testRequest = requests.find((item) => item.path === "/api/v1/admin/founder-notifications/test");
  assert.deepEqual(testRequest.body, { category: "customer_registration", confirm_test: true });
  evidence.checks.labelled_non_financial_test = true;

  await page.getByRole("button", { name: "Retry" }).first().click();
  await page.getByText("Founder notification queued for an audited retry.").waitFor();
  assert.ok(requests.some((item) => item.path.endsWith("/retry")));
  evidence.checks.delivery_history_and_audited_retry = true;

  const themeButton = page.locator("button.theme-toggle").first();
  if ((await page.locator("html").getAttribute("data-theme")) !== "light") await themeButton.click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  await page.screenshot({ path: path.join(screenshotDir, "desktop-light.png"), fullPage: true });
  evidence.screenshots.push("screenshots/desktop-light.png");
  await themeButton.click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await page.screenshot({ path: path.join(screenshotDir, "desktop-dark.png"), fullPage: true });
  evidence.screenshots.push("screenshots/desktop-dark.png");
  evidence.checks.desktop_light_and_dark = true;

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(100);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await page.screenshot({ path: path.join(screenshotDir, "mobile-dark.png"), fullPage: true });
  evidence.screenshots.push("screenshots/mobile-dark.png");
  await themeButton.click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  await page.waitForTimeout(100);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await page.screenshot({ path: path.join(screenshotDir, "mobile-light.png"), fullPage: true });
  evidence.screenshots.push("screenshots/mobile-light.png");
  evidence.checks.mobile_no_overflow = true;
  evidence.checks.zero_page_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
  await context.close();
} finally {
  await browser.close();
  fs.mkdirSync(path.dirname(outputPath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(outputPath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({ passed: true, checks: evidence.checks }));
