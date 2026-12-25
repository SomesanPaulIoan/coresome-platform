import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const outputDir = path.join(repoRoot, "docs", "evidence", "legal-operations");
const screenshotDir = path.join(outputDir, "screenshots");
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
const now = new Date().toISOString();

const mime = new Map([
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".css", "text/css; charset=utf-8"],
  [".svg", "image/svg+xml"],
  [".woff2", "font/woff2"],
  [".png", "image/png"],
]);

const server = http.createServer((request, response) => {
  const pathname = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
  let target = path.join(dist, pathname === "/" ? "index.html" : pathname.replace(/^\/+/, ""));
  if (!target.startsWith(dist) || !fs.existsSync(target) || fs.statSync(target).isDirectory()) {
    target = path.join(dist, "index.html");
  }
  response.setHeader("Content-Type", mime.get(path.extname(target)) ?? "application/octet-stream");
  response.end(fs.readFileSync(target));
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const address = server.address();
const base = `http://127.0.0.1:${address.port}`;

const customer = {
  id: "usr-legal-browser",
  email: "legal-browser@example.test",
  display_name: "Legal Browser",
  role: "customer",
  status: "APPROVED",
  email_verified: true,
  can_deploy: true,
  theme_preference: "light",
  created_at: now,
  approved_at: now,
  last_login_at: now,
};
const admin = { ...customer, id: "usr-legal-admin", email: "admin@example.test", display_name: "Legal Admin", role: "admin" };

function json(route, body, status = 200) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

function legalCatalog() {
  return {
    package: { id: "coresome-legal-framework", version: "commercial-2026-12-25", publication_date: "2026-12-25", effective_date: "2026-12-25", status: "ACTIVE" },
    documents: [
      { slug: "terms", title: "Terms of Service", version: "commercial-2026-12-25", language: "en", public_path: "/legal/en/terms", required_at_registration: true },
      { slug: "privacy", title: "Privacy Policy", version: "commercial-2026-12-25", language: "en", public_path: "/legal/en/privacy", required_at_registration: true },
    ],
    registration_requirements: [
      { slug: "terms", title: "Terms of Service", version: "commercial-2026-12-25", language: "en", public_path: "/legal/en/terms" },
      { slug: "privacy", title: "Privacy Policy", version: "commercial-2026-12-25", language: "en", public_path: "/legal/en/privacy" },
    ],
    checkout_requirements: [],
    immediate_performance: { version: "immediate-1", statement: "I request immediate performance and understand the proportionate-charge rule.", statement_sha256: "a".repeat(64), separate_from_terms: true },
  };
}

function accountLegalData(includeExport = false) {
  return {
    catalog: legalCatalog(),
    reacceptance: { required: false, package_version: "commercial-2026-12-25", effective_date: "2026-12-25", documents: [] },
    acceptances: [{ id: "acc-1", document_slug: "terms", version: "commercial-2026-12-25", language: "en", context: "REGISTRATION", order_reference: null, acceptance_kind: "CONTRACT_ACCEPTANCE", accepted_at: now }],
    immediate_performance_consents: [],
    withdrawal_requests: [],
    closure_requests: [],
    privacy_requests: includeExport ? [{
      id: "priv-export-1", request_type: "EXPORT", status: "COMPLETED", received_at: now,
      due_at: now, response_summary: "Personal-data export generated.",
      export: { artifact_id: "pexport-1", content_sha256: "b".repeat(64), expires_at: now, download_available: true },
    }] : [],
    legal_hold_active: false,
    retention: { workspace: "Customer Workspaces persist across Stop and are deleted by explicit permanent Terminate.", automatic_non_payment_deletion: false },
  };
}

function legalOverview(cases = []) {
  const account = { id: customer.id, email: customer.email, display_name: customer.display_name, status: "APPROVED" };
  return {
    summary: { withdrawals_open: 1, closure_requests_open: 0, privacy_requests_open: 0, open_compensation_cases: cases.length, active_legal_holds: 0, vendor_contract_confirmations_required: 3 },
    accounts: [account],
    withdrawals: [], closures: [], privacy_requests: [], legal_holds: [], compensation_cases: cases,
    retention_policies: [{ data_class: "AUTH_SESSIONS", description: "Expired sessions", retention_days: 7, minimum_days: 1, enabled: true, legal_basis: "Security", last_run_at: null, last_deleted_count: 0 }],
    retention_runs: [],
    vendors: [{ id: "smartbill", vendor_name: "SmartBill", legal_entity: "Intelligent IT S.R.L.", role: "PROCESSOR", contract_status: "CONTRACT_CONFIRMATION_REQUIRED", verification_status: "EXTERNAL_ACTION_REQUIRED", processing_location: "Romania", transfer_mechanism: "EEA contract confirmation required", evidence_url: "https://www.smartbill.ro/politica-de-confidentialitate", evidence_reference: "", notes: "Public role verified.", next_review_at: now }],
  };
}

function attach(page, events) {
  page.on("console", (message) => { if (message.type() === "error") events.push({ kind: "console", text: message.text().slice(0, 300) }); });
  page.on("pageerror", (error) => events.push({ kind: "pageerror", text: String(error).slice(0, 300) }));
}

async function noOverflow(page, label) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false, `${label} overflowed`);
}

const browser = await chromium.launch({ executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox", "--no-proxy-server"] });
const checks = {};
const screenshots = [];

try {
  {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    const events = [];
    attach(page, events);
    let registered = null;
    await page.route("**/api/v1/**", async (route) => {
      const request = route.request();
      const pathname = new URL(request.url()).pathname;
      if (pathname === "/api/v1/auth/session") return json(route, { authenticated: false });
      if (pathname === "/api/v1/public/legal-documents") return json(route, legalCatalog());
      if (pathname === "/api/v1/auth/register" && request.method() === "POST") {
        registered = request.postDataJSON();
        return json(route, { message: "Account activated. Check your email to verify the account." }, 202);
      }
      return json(route, {});
    });
    await page.goto(`${base}/register`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: "Accept your invitation" }).waitFor();
    await page.getByLabel("Email address").fill("new-legal@example.test");
    await page.getByLabel("Display name").fill("New Legal User");
    await page.getByLabel("Invitation code").fill("cor_fixture_only_registration_code");
    await page.getByLabel("Password", { exact: true }).fill("New-Legal-Password-42!");
    await page.getByLabel("Confirm password", { exact: true }).fill("New-Legal-Password-42!");
    const submit = page.getByRole("button", { name: "Create account" });
    assert.equal(await submit.isDisabled(), true);
    await page.getByText(/I accept the current/).click();
    await page.getByText(/I acknowledge the current/).click();
    assert.equal(await submit.isDisabled(), false);
    await noOverflow(page, "registration");
    await submit.click();
    await page.getByRole("heading", { name: "Account activated" }).waitFor();
    assert.equal(registered.confirm_password, "New-Legal-Password-42!");
    assert.equal(registered.accept_terms, true);
    assert.equal(registered.acknowledge_privacy, true);
    assert.equal(registered.terms_version, "commercial-2026-12-25");
    assert.equal(registered.privacy_version, "commercial-2026-12-25");
    assert.deepEqual(events, []);
    await page.screenshot({ path: path.join(screenshotDir, "registration-mobile.png"), fullPage: true });
    screenshots.push("registration-mobile.png");
    checks.registration_versioned_acceptance = true;
    await context.close();
  }

  {
    const context = await browser.newContext({ viewport: { width: 1180, height: 900 } });
    const page = await context.newPage();
    const events = [];
    attach(page, events);
    let submitted = null;
    let idempotency = "";
    await page.route("**/api/v1/**", async (route) => {
      const request = route.request();
      const pathname = new URL(request.url()).pathname;
      if (pathname === "/api/v1/auth/session") return json(route, { authenticated: false });
      if (pathname === "/api/v1/consumer-withdrawals" && request.method() === "POST") {
        submitted = request.postDataJSON();
        idempotency = request.headers()["idempotency-key"] ?? "";
        return json(route, {
          accepted: true,
          request: { id: "wdr-browser-1", status: "RECEIVED", received_at: now },
          receipt: { receipt_reference: "WDR-20261225-BROWSER1", request_id: "wdr-browser-1", received_at: now, contract_reference: submitted.contract_reference, service_description: submitted.service_description, status: "RECEIVED", confirmation: "Coresome received your withdrawal request.", next_steps: "Coresome will review the covered contract." },
        }, 201);
      }
      return json(route, {});
    });
    await page.goto(`${base}/withdraw`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: "Withdraw from a Coresome contract" }).waitFor();
    await page.getByLabel("Consumer name").fill("Consumer Example");
    await page.getByLabel("Account or checkout email").fill("consumer@example.test");
    await page.getByLabel("Payment or instance reference").fill("pay-browser-1");
    await page.getByLabel("Covered service", { exact: true }).fill("USD service-credit purchase");
    const confirm = page.getByRole("button", { name: "Confirm withdrawal" });
    assert.equal(await confirm.isDisabled(), true);
    await page.getByText(/I understand that withdrawal ends/).click();
    assert.equal(await confirm.isDisabled(), false);
    await noOverflow(page, "withdrawal");
    await confirm.click();
    await page.getByRole("heading", { name: "WDR-20261225-BROWSER1" }).waitFor();
    assert.equal(submitted.confirm_withdrawal, true);
    assert.equal(submitted.acknowledge_effect, true);
    assert.ok(idempotency.length >= 8);
    assert.deepEqual(events, []);
    await page.screenshot({ path: path.join(screenshotDir, "withdrawal-desktop.png"), fullPage: true });
    screenshots.push("withdrawal-desktop.png");
    checks.public_withdrawal_and_durable_receipt = true;
    await context.close();
  }

  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 940 } });
    const page = await context.newPage();
    const events = [];
    attach(page, events);
    let exported = false;
    let exportRequest = null;
    let reaccepted = false;
    let reacceptanceRequest = null;
    await page.route("**/api/v1/**", async (route) => {
      const request = route.request();
      const pathname = new URL(request.url()).pathname;
      if (pathname === "/api/v1/auth/session") return json(route, { authenticated: true, user: customer });
      if (pathname === "/api/v1/account/notifications") return json(route, { unread_count: 0, items: [] });
      if (pathname === "/api/v1/billing/summary") return json(route, { real: { balance_usd: 12 }, available_after_open_usage_usd: 12 });
      if (pathname === "/api/v1/account/legal") {
        const payload = accountLegalData(exported);
        if (!reaccepted) {
          payload.reacceptance = {
            required: true,
            package_version: "commercial-2026-12-25",
            effective_date: "2026-12-25",
            documents: legalCatalog().documents.filter((item) => ["terms", "privacy"].includes(item.slug)),
          };
        }
        return json(route, payload);
      }
      if (pathname === "/api/v1/account/legal/reacceptance" && request.method() === "POST") {
        reacceptanceRequest = request.postDataJSON();
        reaccepted = true;
        return json(route, { accepted: true, package_version: "commercial-2026-12-25" }, 201);
      }
      if (pathname === "/api/v1/privacy/requests" && request.method() === "POST") {
        exportRequest = request.postDataJSON();
        exported = true;
        return json(route, { status: "COMPLETED", artifact: { download_available: true } }, 201);
      }
      if (pathname === "/api/v1/privacy/exports/pexport-1/download") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ schema: "coresome-personal-data-export-v1", account: customer }) });
      return json(route, {});
    });
    await page.goto(`${base}/dashboard/legal`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: "Legal agreements & privacy" }).waitFor();
    const reacceptance = page.locator(".legal-reacceptance-card");
    await reacceptance.getByRole("heading", { name: "Review and accept version commercial-2026-12-25" }).waitFor();
    await reacceptance.locator("input[type='checkbox']").nth(0).check();
    await reacceptance.locator("input[type='checkbox']").nth(1).check();
    await reacceptance.getByRole("button", { name: "Confirm updated documents" }).click();
    await page.getByText("Your acceptance of the updated contractual framework was recorded.").waitFor();
    assert.equal(reacceptanceRequest.accept_terms, true);
    assert.equal(reacceptanceRequest.acknowledge_privacy, true);
    assert.equal(reacceptanceRequest.terms_version, "commercial-2026-12-25");
    assert.equal(reacceptanceRequest.privacy_version, "commercial-2026-12-25");
    assert.equal(await page.locator(".legal-reacceptance-card").count(), 0);
    checks.existing_customer_reacceptance = true;
    await page.getByRole("heading", { name: "Accepted versions" }).waitFor();
    const deletion = page.getByRole("button", { name: "Request account deletion review" });
    assert.equal(await deletion.isDisabled(), true);
    await page.getByText(/I understand that active instances must be terminated/).click();
    assert.equal(await deletion.isDisabled(), false);
    await page.getByRole("button", { name: "Request personal-data export" }).click();
    await page.getByText("Your temporary export is ready").waitFor();
    assert.equal(exportRequest.request_type, "EXPORT");
    await page.getByRole("button", { name: "Download JSON" }).waitFor();
    await noOverflow(page, "account legal");
    assert.deepEqual(events, []);
    await page.screenshot({ path: path.join(screenshotDir, "account-privacy-desktop.png"), fullPage: true });
    screenshots.push("account-privacy-desktop.png");
    checks.customer_export_deletion_and_closure_ui = true;
    await context.close();
  }

  {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    const events = [];
    attach(page, events);
    let cases = [];
    let created = null;
    await page.route("**/api/v1/**", async (route) => {
      const request = route.request();
      const pathname = new URL(request.url()).pathname;
      if (pathname === "/api/v1/auth/session") return json(route, { authenticated: true, user: admin });
      if (pathname === "/api/v1/admin/legal/overview") return json(route, legalOverview(cases));
      if (pathname === "/api/v1/admin/legal/cases" && request.method() === "POST") {
        created = request.postDataJSON();
        const item = { id: "case-browser-1", user_id: created.user_id, customer_email: customer.email, case_type: created.case_type, status: "OPEN", incident_reference: created.incident_reference, summary: created.summary, requested_remedy: created.requested_remedy, decision_basis: "", withdrawal_request_id: null, created_at: now, completed_at: null, actions: [] };
        cases = [item];
        return json(route, item, 201);
      }
      return json(route, {});
    });
    await page.goto(`${base}/admin/legal-operations`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: "Legal operations" }).waitFor();
    await page.getByRole("tab", { name: "Compensation" }).click();
    await page.getByRole("button", { name: "New case" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Customer account").selectOption(customer.id);
    await dialog.getByLabel("Factual summary").fill("Measured outage and exact charge correction");
    await dialog.getByRole("button", { name: "Create case" }).click();
    await page.getByText("Compensation case created").waitFor();
    assert.equal(created.case_type, "INFRASTRUCTURE_INCIDENT");
    await page.getByText("Measured outage and exact charge correction").waitFor();
    await page.getByRole("tab", { name: "Vendor register" }).click();
    await page.getByText("Intelligent IT S.R.L.").waitFor();
    await noOverflow(page, "admin legal operations");
    assert.deepEqual(events, []);
    await page.screenshot({ path: path.join(screenshotDir, "admin-legal-operations-mobile.png"), fullPage: true });
    screenshots.push("admin-legal-operations-mobile.png");
    checks.admin_integrated_case_and_vendor_workflow = true;
    await context.close();
  }

  const evidence = { suite: "legal-operations", checked_at: new Date().toISOString(), mode: "generated-production-bundle-with-mocked-api", passed: true, checks, screenshots, browser_events: [] };
  fs.writeFileSync(path.join(outputDir, "browser-acceptance.json"), `${JSON.stringify(evidence, null, 2)}\n`);
  console.log(JSON.stringify(evidence));
} finally {
  await browser.close();
  await new Promise((resolve) => server.close(resolve));
}
