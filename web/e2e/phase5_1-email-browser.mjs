import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const screenshotDir = path.join(repoRoot, "screenshots", "phase5_1");
const evidencePath = path.join(repoRoot, "docs", "evidence", "phase5_1", "email-browser.json");
fs.mkdirSync(screenshotDir, { recursive: true });
fs.mkdirSync(path.dirname(evidencePath), { recursive: true, mode: 0o700 });

const now = new Date().toISOString();
const adminUser = {
  id: "usr-admin-synthetic",
  email: "admin@coresome.eu",
  display_name: "Synthetic Administrator",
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

const adminOverview = {
  infrastructure: { summary: {}, operations: {}, locations: [], hosts: [], gpus: [] },
  customers: [],
  instances: [],
  support: { unread_tickets: 0 },
  launch_state: { blockers: ["Synthetic browser regression data"] },
};

const identity = (name, imap = false) => ({
  address: `${name}@coresome.eu`,
  smtp_configured: true,
  smtp_error: null,
  smtp_host: "smtp.purelymail.com",
  smtp_port: 465,
  smtp_security: "ssl",
  imap_required: imap,
  imap_configured: imap ? true : null,
  imap_error: null,
  smtp_status: "READY",
  imap_status: imap ? "READY" : "NOT_APPLICABLE",
  smtp_last_checked_at: now,
  smtp_last_success_at: now,
  smtp_last_error: null,
  imap_last_checked_at: imap ? now : null,
  imap_last_success_at: imap ? now : null,
  imap_last_error: null,
  last_test_at: now,
  last_test_status: "ACCEPTED",
  last_test_error: null,
});

const emailStatus = {
  enabled: true,
  provider: "purelymail",
  configured: true,
  credentials_pending: false,
  identities: {
    alerts: { ...identity("alerts"), remote_manager: "external_monitor" },
    billing: identity("billing"),
    noreply: identity("noreply"),
    support: identity("support", true),
    contact: identity("contact", true),
  },
  outbox: {
    transactional: { QUEUED: 2, SENT: 12, FAILED: 1 },
    billing: { PENDING_EMAIL_CREDENTIALS: 0, SENT: 2 },
  },
  failed_messages: [
    {
      id: "mail-synthetic-failed",
      source: "transactional",
      identity: "support",
      template: "support_reply",
      subject: "Re: Synthetic support response",
      status: "FAILED",
      attempt_count: 1,
      error: "SMTP_DISCONNECTED: synthetic provider interruption",
      updated_at: now,
      recipient: "c***@example.invalid",
    },
  ],
  events: [
    { id: "evt-1", identity: "alerts", direction: "OUTBOUND", event_type: "SMTP_TEST", status: "ACCEPTED", message_id: "<synthetic@coresome.eu>", detail: {}, created_at: now },
    { id: "evt-2", identity: "support", direction: "INBOUND", event_type: "IMAP_DELIVERY", status: "ACCEPTED", message_id: "<synthetic-in@example.invalid>", detail: {}, created_at: now },
  ],
  mailboxes: {
    support: { identity: "support", uidvalidity: "100", last_uid: 42, last_success_at: now, last_error: null, updated_at: now },
    contact: { identity: "contact", uidvalidity: "101", last_uid: 7, last_success_at: now, last_error: null, updated_at: now },
  },
  test_recipient: "paul.somesan02@gmail.com",
  last_success_at: now,
  pending_account_messages: 2,
  pending_billing_messages: 0,
  sender_domain_allowed: true,
};

const notificationSettings = {
  version: 1,
  enabled: true,
  recipient: "paul.somesan02@gmail.com",
  minimum_severity: "warning",
  grouping_window_s: 120,
  reminder_interval_s: 21600,
  admin_url: "https://coresome.eu/admin",
  thresholds: {
    gpu_temperature_c: 85,
    storage_free_bytes: 5 * 1024 ** 3,
    api_error_rate_percent: 5,
    api_latency_ms: 2000,
    workload_failure_rate_percent: 10,
  },
  categories: {},
  maintenance_windows: [],
};

const notificationsPayload = {
  settings: notificationSettings,
  recipient: "paul.somesan02@gmail.com",
  recipient_fixed: true,
  category_definitions: {},
  delivery: {
    operational: false,
    status: "configured_not_yet_verified",
    configured: true,
    credentials_pending: false,
    ready: false,
    sender_address: "alerts@coresome.eu",
    smtp_security: "ssl",
    recipient: "paul.somesan02@gmail.com",
    pending_queue: 0,
    failed_24h: 0,
    last_attempt_at: now,
    last_success_at: null,
    last_error: "SMTPSenderRefused",
  },
  transactional: emailStatus,
  email_integration: emailStatus,
  control: { available: true, error: null, synced: true, sync_error: null, settings_version: 1, synced_version: 1 },
  monitor: { host_id: "rig2", generated_at: now, checks: {}, failures: [], fleet_observations: 0 },
  alert_state: { active_incidents: [], outbox: [], history: [] },
  test_requests: [],
  updated_at: now,
};

const enquirySummary = {
  id: "enq-synthetic",
  identity: "contact",
  name: "Synthetic Prospect",
  email: "prospect@example.invalid",
  company: "Synthetic Demo SRL",
  subject: "Synthetic GPU capacity enquiry",
  status: "OPEN",
  unread: true,
  message_count: 1,
  last_message: "We would like to discuss a multi-GPU capacity plan.",
  assigned_to: null,
  created_at: now,
  updated_at: now,
};

const enquiryDetail = {
  ...enquirySummary,
  closed_at: null,
  messages: [
    {
      id: "cmsg-synthetic",
      author_role: "customer",
      author_name: "Synthetic Prospect",
      author_email: "prospect@example.invalid",
      body: "We would like to discuss a multi-GPU capacity plan.",
      attachments: [
        { id: "att-synthetic", filename: "requirements.pdf", content_type: "application/pdf", size_bytes: 20480, sha256: "a".repeat(64) },
      ],
      created_at: now,
    },
  ],
};

function contentType(file) {
  return {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".json": "application/json",
  }[path.extname(file)] || "application/octet-stream";
}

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

const evidence = {
  phase: "5.1-email-browser",
  synthetic_data_only: true,
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

function attach(page) {
  page.on("console", (message) => {
    if (message.type() === "error") evidence.browser_events.push({ kind: "console", text: message.text().slice(0, 300) });
  });
  page.on("pageerror", (error) => evidence.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 300) }));
  page.on("response", (response) => {
    if (response.status() >= 400) {
      evidence.browser_events.push({ kind: "http", path: new URL(response.url()).pathname, status: response.status() });
    }
  });
}

async function capture(page, name) {
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(100);
  await page.screenshot({ path: path.join(screenshotDir, name), fullPage: true, animations: "disabled" });
  evidence.screenshots.push(name);
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 5; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(80);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

let contactSubmission = null;
let replySubmission = null;

async function makePage({ admin = false, viewport }) {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  attach(page);
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const method = request.method();
    let payload = {};
    let status = 200;
    if (pathname === "/api/v1/auth/session") {
      payload = { authenticated: admin, user: admin ? adminUser : null };
    } else if (pathname === "/api/v1/account/notifications") {
      payload = { unread_count: 0, items: [] };
    } else if (pathname === "/api/v1/admin/overview") {
      payload = adminOverview;
    } else if (pathname === "/api/v1/admin/notifications") {
      payload = notificationsPayload;
    } else if (pathname === "/api/v1/admin/mfa") {
      payload = { email: adminUser.email, enabled: false, enrolled_at: null, enrollment_pending: false, recovery_codes_remaining: 0 };
    } else if (pathname === "/api/v1/admin/email/status") {
      payload = emailStatus;
    } else if (pathname === "/api/v1/admin/email/test" || pathname === "/api/v1/admin/email/probe") {
      payload = { recipient: "paul.somesan02@gmail.com", results: ["billing", "noreply", "support", "contact"].map((key) => ({ identity: key, status: "ACCEPTED" })) };
    } else if (pathname === "/api/v1/admin/email/sync") {
      payload = { enabled: true, mailboxes: [{ identity: "support", status: "COMPLETED" }, { identity: "contact", status: "COMPLETED" }] };
    } else if (pathname === "/api/v1/admin/email/outbox/retry" && method === "POST") {
      payload = { source: "transactional", id: "mail-synthetic-failed", retried: true };
    } else if (pathname === "/api/v1/admin/support/tickets") {
      payload = { tickets: [], total: 0, limit: 25, offset: 0, has_more: false, categories: {}, statuses: {} };
    } else if (pathname === "/api/v1/admin/email/enquiries") {
      payload = { enquiries: [enquirySummary], total: 1, limit: 25, offset: 0, has_more: false };
    } else if (pathname === "/api/v1/admin/email/enquiries/enq-synthetic/messages" && method === "POST") {
      replySubmission = request.postDataJSON();
      enquiryDetail.messages.push({
        id: "cmsg-admin-synthetic",
        author_role: "admin",
        author_name: "Synthetic Administrator",
        author_email: "admin@coresome.eu",
        body: replySubmission.body,
        attachments: [],
        created_at: now,
      });
      payload = enquiryDetail;
      status = 201;
    } else if (pathname === "/api/v1/admin/email/enquiries/enq-synthetic") {
      payload = enquiryDetail;
    } else if (pathname === "/api/v1/public/contact" && method === "POST") {
      contactSubmission = request.postDataJSON();
      payload = { accepted: true, reference: "enq-synthetic-contact" };
      status = 202;
    }
    await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(payload) });
  });
  return { context, page };
}

try {
  const publicPage = await makePage({ viewport: { width: 1440, height: 1000 } });
  await publicPage.page.goto(`${base}/contact`, { waitUntil: "domcontentloaded" });
  await publicPage.page.getByRole("heading", { name: "Contact Coresome", exact: true }).waitFor();
  await publicPage.page.getByLabel("Full name").fill("Synthetic Prospect");
  await publicPage.page.getByLabel("Work email").fill("prospect@example.invalid");
  await publicPage.page.getByLabel(/Company/).fill("Synthetic Demo SRL");
  await publicPage.page.getByLabel("Subject").fill("Synthetic capacity enquiry");
  await publicPage.page.getByLabel("Message").fill("We would like to discuss a dedicated multi-GPU workload for our European team.");
  assert.equal(await publicPage.page.getByRole("button", { name: "Send enquiry", exact: true }).isDisabled(), true);
  await publicPage.page.getByRole("checkbox").check();
  await setTheme(publicPage.page, "light");
  await capture(publicPage.page, "contact-form-light-1440.png");
  await publicPage.page.getByRole("button", { name: "Send enquiry", exact: true }).click();
  await publicPage.page.getByText("Enquiry received", { exact: true }).waitFor();
  assert.equal(contactSubmission.privacy_acknowledged, true);
  assert.equal(contactSubmission.email, "prospect@example.invalid");
  await setTheme(publicPage.page, "dark");
  await publicPage.page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await publicPage.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
  await capture(publicPage.page, "contact-form-dark-390.png");
  await publicPage.context.close();
  evidence.checks.contact_form_validation_and_submission = true;
  evidence.checks.contact_mobile_no_overflow = true;

  const adminPage = await makePage({ admin: true, viewport: { width: 1440, height: 1000 } });
  await adminPage.page.goto(`${base}/admin?tab=notifications`, { waitUntil: "domcontentloaded" });
  await adminPage.page.getByRole("heading", { name: "Purelymail identity health", exact: true }).waitFor({ timeout: 30_000 });
  await adminPage.page
    .getByText("alerts@coresome.eu", { exact: true })
    .first()
    .waitFor({ timeout: 30_000 });
  const emailBody = await adminPage.page.locator("body").innerText();
  for (const address of ["alerts@coresome.eu", "billing@coresome.eu", "noreply@coresome.eu", "support@coresome.eu", "contact@coresome.eu"]) {
    assert.ok(emailBody.includes(address), `missing ${address}`);
  }
  assert.match(emailBody, /SMTP only/);
  assert.match(emailBody, /External monitor/);
  assert.match(emailBody, /synthetic provider interruption/);
  await adminPage.page.getByRole("button", { name: "Test commercial identities", exact: true }).click();
  await adminPage.page.getByText(/billing: ACCEPTED/).waitFor({ timeout: 10_000 });
  await adminPage.page.getByRole("button", { name: "Retry", exact: true }).click();
  await adminPage.page.getByText("Message queued for retry.", { exact: true }).waitFor({ timeout: 10_000 });
  await setTheme(adminPage.page, "light");
  await capture(adminPage.page, "email-health-light-1440.png");
  await setTheme(adminPage.page, "dark");
  await capture(adminPage.page, "email-health-dark-1440.png");
  await adminPage.page.setViewportSize({ width: 390, height: 844 });
  assert.equal(await adminPage.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true);
  await capture(adminPage.page, "email-health-dark-390.png");
  await adminPage.context.close();
  evidence.checks.identity_health_visible = true;
  evidence.checks.test_all_and_retry_actions = true;
  evidence.checks.email_health_mobile_no_overflow = true;

  const supportPage = await makePage({ admin: true, viewport: { width: 1440, height: 1000 } });
  await supportPage.page.goto(`${base}/admin?tab=support`, { waitUntil: "domcontentloaded" });
  await supportPage.page.getByRole("tab", { name: "Email & enquiries", exact: true }).waitFor({ timeout: 30_000 });
  await supportPage.page.getByRole("tab", { name: "Email & enquiries", exact: true }).click();
  await supportPage.page.getByText("Synthetic GPU capacity enquiry", { exact: true }).first().waitFor({ timeout: 30_000 });
  await supportPage.page.getByRole("link", { name: /requirements\.pdf/ }).waitFor({ timeout: 30_000 });
  await supportPage.page.getByLabel("Reply by email").fill("Thank you. The Coresome commercial team will contact you with the next steps.");
  await supportPage.page.getByRole("button", { name: "Send reply", exact: true }).click();
  await supportPage.page.getByText("Reply queued through the Purelymail identity.", { exact: true }).waitFor({ timeout: 10_000 });
  assert.match(replySubmission.body, /commercial team/);
  await setTheme(supportPage.page, "light");
  await capture(supportPage.page, "support-email-inbox-light-1440.png");
  await supportPage.context.close();
  evidence.checks.support_email_inbox_and_reply = true;

  evidence.checks.zero_browser_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
} finally {
  await browser.close();
  server.close();
  fs.writeFileSync(evidencePath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({ passed: true, checks: evidence.checks, screenshots: evidence.screenshots.length }));
